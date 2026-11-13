"""Standalone Metis web UI.

Serves the vendored dashboard plugin (the same screens as the Hermes dashboard tab)
and the plugin's ``/api/plugins/personal-assistant`` routes. Reads and writes run
in-process against PostgreSQL and the service layer. Nothing here imports hermes-agent
or the Hermes dashboard.

Run it with ``python -m personal_assistant_api.metis_ui``. It listens on 127.0.0.1:8787
unless METIS_UI_HOST / METIS_UI_PORT say otherwise, and it refuses 0.0.0.0 unless
METIS_UI_ALLOW_PUBLIC_BIND=true (the compose file sets that only inside the container,
and publishes the host port on 127.0.0.1).
"""

from __future__ import annotations

import html
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from personal_assistant_api.metis_auth import (
    ABSOLUTE_SECONDS,
    COOKIE_NAME,
    IDLE_SECONDS,
    MetisAuthConfigError,
    MetisUiSettings,
    credentials_match,
    read_session,
    settings_from_env,
    sign_session,
)
from personal_assistant_api.metis_fixtures import router as fixture_router

_STATIC = Path(__file__).resolve().parent / "metis_ui_static"
_ICONS = {
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
    "icon-maskable.png": "image/png",
    "apple-touch-icon.png": "image/png",
}
_PUBLIC_GET = {
    "/health",
    "/login",
    "/manifest.webmanifest",
    "/sw.js",
    "/favicon.ico",
    "/apple-touch-icon.png",
    "/assets/metis.css",
}
_PUBLIC_HOSTS = {"0.0.0.0", "::", "[::]"}
_SLIDE_WHEN_REMAINING = 6 * 60 * 60
_LOGIN_LIMIT = 10
_LOGIN_WINDOW = 15 * 60
_MAX_PASSWORD_CHARS = 1024
# Where a signed-out visit may ask to return to after login (``/login?next=...``). Only these
# same-origin pages are accepted, so ``next`` can never become an open redirect.
_NEXT_PATHS = {"/", "/desktop", "/desktop/"}


def safe_next(value: object) -> str | None:
    """Return ``value`` when it is one of the app's own pages, else None (no open redirect)."""
    if not isinstance(value, str) or not value or len(value) > 64:
        return None
    if any(not ch.isprintable() or ch in "\\\t\r\n" for ch in value):
        return None
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or parts.query or parts.fragment:
        return None
    if not value.startswith("/") or value.startswith("//"):
        return None
    return value if value in _NEXT_PATHS else None


class _LoginThrottle:
    def __init__(self) -> None:
        self._attempts: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def too_many(self, key: str, now: float) -> bool:
        with self._lock:
            recent = [stamp for stamp in self._attempts.get(key, []) if now - stamp < _LOGIN_WINDOW]
            self._attempts[key] = recent
            return len(recent) >= _LOGIN_LIMIT

    def record_failure(self, key: str, now: float) -> None:
        with self._lock:
            self._attempts.setdefault(key, []).append(now)


def repo_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "hermes" / "dashboard-plugin").is_dir():
            return parent
    return None


def plugin_dir() -> Path:
    override = os.environ.get("METIS_PLUGIN_DIR", "").strip()
    if override:
        return Path(override)
    root = repo_root()
    if root is None:
        raise MetisAuthConfigError(
            "METIS_PLUGIN_DIR is not set and the vendored plugin was not found"
        )
    return root / "hermes" / "dashboard-plugin" / "personal-assistant" / "dashboard"


def vendor_dir() -> Path:
    override = os.environ.get("METIS_UI_VENDOR_DIR", "").strip()
    if override:
        return Path(override)
    root = repo_root()
    if root is None:
        raise MetisAuthConfigError(
            "METIS_UI_VENDOR_DIR is not set and the React files were not found"
        )
    return root / "hermes" / "mobile-portal" / "static" / "vendor"


def resolve_bind(
    host: str | None, port: int | None, *, allow_public: bool
) -> tuple[str, int]:
    chosen = (host or "127.0.0.1").strip() or "127.0.0.1"
    chosen_port = 8787 if port is None else port
    if chosen_port < 1 or chosen_port > 65535:
        raise MetisAuthConfigError("METIS_UI_PORT must be between 1 and 65535")
    if chosen in _PUBLIC_HOSTS and not allow_public:
        raise MetisAuthConfigError(
            "Refusing to listen on a public interface. Bind 127.0.0.1 and publish the "
            "port with tailscale serve. Inside a container whose host port is published "
            "on 127.0.0.1 only, set METIS_UI_ALLOW_PUBLIC_BIND=true."
        )
    return chosen, chosen_port


def _require_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise MetisAuthConfigError(f"{label} is missing ({path})")
    return path


def _mount_data(app: FastAPI, settings: MetisUiSettings) -> None:
    if settings.fixtures:
        app.include_router(fixture_router, prefix="/api/plugins/personal-assistant")
        return
    os.environ["METIS_PLUGIN_BACKEND"] = "inprocess"
    directory = plugin_dir()
    _require_file(directory / "plugin_api.py", "Metis plugin API")
    _require_file(directory / "harness_ops.py", "Metis plugin operations")
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    import plugin_api

    # File uploads (inbox + knowledge attachments). Mounted first and under the same prefix, so
    # the session middleware below guards them exactly like the plugin's own routes.
    from personal_assistant_api.metis_attachments import router as attachments_router

    app.include_router(attachments_router, prefix="/api/plugins/personal-assistant")
    # Activity tab (workouts, steps, sleep, weight, Samsung Health upload), same guard.
    from personal_assistant_api.metis_activity import router as activity_router

    app.include_router(activity_router, prefix="/api/plugins/personal-assistant")
    app.include_router(plugin_api.router, prefix="/api/plugins/personal-assistant")
    # Desktop view (/desktop): a few extra read-only routes, behind the same middleware.
    from personal_assistant_api.metis_desktop import router as desktop_router

    app.include_router(desktop_router, prefix="/api/plugins/personal-assistant/desktop")


def _page(title: str, body: str, *, register_worker: bool) -> str:
    worker = ""
    if register_worker:
        worker = (
            "<script>if ('serviceWorker' in navigator) {"
            "navigator.serviceWorker.register('/sw.js');}</script>"
        )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#141311">
<meta name="robots" content="noindex">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png">
<link rel="apple-touch-icon" sizes="180x180" href="/icons/apple-touch-icon.png">
<meta name="apple-mobile-web-app-title" content="Metis">
<meta name="application-name" content="Metis">
<link rel="stylesheet" href="/assets/metis.css">
<title>{title}</title>
<script>
if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {{
  document.documentElement.classList.add("dark");
}}
</script>
</head>
<body>
{body}
{worker}
</body>
</html>
"""


def _login_page(error: str = "", next_path: str | None = None) -> str:
    # ``error`` is one of the fixed sentences below, never a request value. ``next_path`` has
    # already been through safe_next (one of the app's own pages) and is escaped anyway.
    message = f'<p class="error">{error}</p>' if error else ""
    next_value = html.escape(next_path or "", quote=True)
    body = f"""
<main class="metis-login">
  <form method="post" action="/login">
    <input type="hidden" name="next" id="metis-next" value="{next_value}">
    <h1>Metis</h1>
    <p>Sign in to your notes, tasks, and the rest of the harness.</p>
    {message}
    <label>Username
      <input name="username" autocomplete="username" required autofocus>
    </label>
    <label>Passphrase
      <input name="password" type="password" autocomplete="current-password" required>
    </label>
    <button type="submit">Sign in</button>
  </form>
</main>
<script>
// Desktop view: with no explicit ?next, return to the view that was used last on this device.
(function () {{
  try {{
    var n = document.getElementById("metis-next");
    if (n && !n.value && localStorage.getItem("metis.view.last") === "desktop") n.value = "/desktop";
  }} catch (e) {{}}
}})();
</script>
"""
    # The worker is registered here too: an installed app or a first visit lands on /login,
    # and Chrome offers "Install app" from whichever page it is on.
    return _page("Sign in — Metis", body, register_worker=True)


def _app_page(fixtures: bool) -> str:
    banner = ""
    if fixtures:
        banner = (
            '<p class="metis-sample">Sample data. These screens are not reading your notes.</p>'
        )
    body = f"""
<header class="metis-topbar">
  <strong>Metis</strong>
  <span style="display:flex;align-items:center;gap:0.75rem">
    <a href="/desktop" id="metis-desktop-link" title="Open the desktop view (beta)" style="font-size:0.875rem;color:inherit;opacity:0.8">Desktop view <small style="font-size:0.7rem;border:1px solid currentColor;border-radius:0.25rem;padding:0 0.2rem">beta</small></a>
    <form method="post" action="/logout"><button type="submit">Log out</button></form>
  </span>
</header>
{banner}
<script>
// Desktop view preference (localStorage "metis.view.last"): never redirects; when the desktop
// was used last, the top-bar link reads "Back to desktop" so it is one click away.
(function () {{
  try {{
    var a = document.getElementById("metis-desktop-link");
    if (a && localStorage.getItem("metis.view.last") === "desktop") {{
      a.firstChild.nodeValue = "\u2190 Back to desktop ";
      a.style.opacity = "1";
      a.style.fontWeight = "600";
    }}
  }} catch (e) {{}}
}})();
</script>
<div id="root"></div>
<script src="/assets/react.production.min.js"></script>
<script src="/assets/react-dom.production.min.js"></script>
<script>
  window.__HERMES_PLUGIN_SDK__ = {{ React: React }};
  window.__HERMES_PLUGINS__ = {{
    register: function (name, Page) {{ window.__METIS_PAGE__ = Page; }}
  }};
</script>
<script src="/assets/index.js"></script>
<script>
  ReactDOM.createRoot(document.getElementById("root")).render(React.createElement(window.__METIS_PAGE__));
</script>
"""
    return _page("Metis", body, register_worker=True)


def _cookie(response: Response, token: str, settings: MetisUiSettings, max_age: int) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def _origin_ok(request: Request, settings: MetisUiSettings) -> bool:
    origin = request.headers.get("origin")
    if origin is None:
        return True
    origin = origin.rstrip("/")
    if settings.public_origin:
        return origin == settings.public_origin
    parsed = urlsplit(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    return parsed.netloc == request.url.netloc


def _wants_document(request: Request) -> bool:
    if request.method not in {"GET", "HEAD"}:
        return False
    accept = request.headers.get("accept", "")
    return "text/html" in accept


def create_app(settings: MetisUiSettings) -> FastAPI:
    _require_file(_STATIC / "metis.css", "Metis stylesheet")
    _require_file(_STATIC / "manifest.webmanifest", "Metis manifest")
    _require_file(_STATIC / "sw.js", "Metis service worker")
    for name in _ICONS:
        _require_file(_STATIC / "icons" / name, "Metis icon")
    _require_file(plugin_dir() / "dist" / "index.js", "Metis plugin bundle")
    _require_file(plugin_dir() / "dist" / "editor.js", "Metis editor bundle")
    _require_file(vendor_dir() / "react.production.min.js", "React")
    _require_file(vendor_dir() / "react-dom.production.min.js", "React DOM")
    _require_file(_STATIC / "desktop" / "index.html", "Metis desktop view")

    app = FastAPI(title="Metis", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.throttle = _LoginThrottle()
    _mount_data(app, settings)

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        path = request.url.path
        public_get = path in _PUBLIC_GET or path.startswith("/icons/")
        if request.method in {"GET", "HEAD"} and public_get:
            return await call_next(request)
        if path == "/login" and request.method == "POST":
            return await call_next(request)
        now = int(time.time())
        token = request.cookies.get(COOKIE_NAME, "")
        payload = None
        if token:
            payload = read_session(
                token, settings.secret, now=now, username=settings.username
            )
        if payload is None:
            if _wants_document(request) and path in {"/", "/desktop", "/desktop/"}:
                # "/" keeps the plain /login; other pages ask to come back after login.
                target = "/login" if path == "/" else "/login?next=" + quote(path, safe="/")
                return RedirectResponse(target, status_code=303)
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        unsafe = request.method in {"POST", "PUT", "PATCH", "DELETE"}
        if unsafe and not _origin_ok(request, settings):
            return JSONResponse({"detail": "Origin validation failed"}, status_code=403)
        response = await call_next(request)
        remaining = int(payload["idle"]) - now
        if 0 < remaining <= _SLIDE_WHEN_REMAINING:
            idle = min(now + IDLE_SECONDS, int(payload["abs"]))
            if idle > now:
                refreshed = sign_session(
                    settings.username,
                    settings.secret,
                    issued_at=int(payload["iat"]),
                    idle_expires_at=idle,
                    absolute_expires_at=int(payload["abs"]),
                )
                _cookie(response, refreshed, settings, max(int(payload["abs"]) - now, 1))
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request) -> HTMLResponse:
        next_path = safe_next(request.query_params.get("next"))
        return HTMLResponse(_login_page("", next_path), headers={"Cache-Control": "no-store"})

    @app.post("/login")
    async def login(request: Request) -> Response:
        if not _origin_ok(request, settings):
            return JSONResponse({"detail": "Origin validation failed"}, status_code=403)
        form = await request.form()
        username = str(form.get("username") or "")
        password = str(form.get("password") or "")
        next_path = safe_next(form.get("next"))
        client = request.client.host if request.client else "unknown"
        now_f = time.time()
        if app.state.throttle.too_many(client, now_f):
            page = _login_page("Too many attempts. Try again later.", next_path)
            return HTMLResponse(page, status_code=429, headers={"Cache-Control": "no-store"})
        too_long = len(password) > _MAX_PASSWORD_CHARS
        checked = password[:_MAX_PASSWORD_CHARS]
        if too_long or not credentials_match(username, checked, settings):
            app.state.throttle.record_failure(client, now_f)
            return HTMLResponse(
                _login_page("Invalid credentials.", next_path),
                status_code=401,
                headers={"Cache-Control": "no-store"},
            )
        now = int(now_f)
        token = sign_session(
            settings.username,
            settings.secret,
            issued_at=now,
            idle_expires_at=now + IDLE_SECONDS,
            absolute_expires_at=now + ABSOLUTE_SECONDS,
        )
        response = RedirectResponse(next_path or "/", status_code=303)
        _cookie(response, token, settings, ABSOLUTE_SECONDS)
        return response

    @app.post("/logout")
    def logout() -> Response:
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(
            COOKIE_NAME,
            path="/",
            httponly=True,
            secure=settings.cookie_secure,
            samesite="strict",
        )
        return response

    @app.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        return HTMLResponse(_app_page(settings.fixtures), headers={"Cache-Control": "no-store"})

    @app.get("/desktop", response_class=HTMLResponse)
    @app.get("/desktop/", response_class=HTMLResponse)
    def desktop() -> HTMLResponse:
        """The alternate windowed "desktop" view (beta); same session, same API as /."""
        page = (_STATIC / "desktop" / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})

    @app.get("/manifest.webmanifest")
    def manifest() -> FileResponse:
        return FileResponse(
            _STATIC / "manifest.webmanifest",
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/sw.js")
    def service_worker() -> FileResponse:
        return FileResponse(
            _STATIC / "sw.js",
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    @app.get("/favicon.ico")
    def favicon() -> FileResponse:
        return FileResponse(_STATIC / "icons" / "icon-192.png", media_type="image/png")

    @app.get("/apple-touch-icon.png")
    def apple_touch_icon() -> FileResponse:
        return FileResponse(
            _STATIC / "icons" / "apple-touch-icon.png",
            media_type="image/png",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/icons/{name}")
    def icon(name: str) -> Response:
        media = _ICONS.get(name)
        if media is None:
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(
            _STATIC / "icons" / name,
            media_type=media,
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/assets/metis.css")
    def stylesheet() -> FileResponse:
        return FileResponse(
            _STATIC / "metis.css",
            media_type="text/css",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/assets/{name}")
    def asset(name: str) -> Response:
        if name in {"react.production.min.js", "react-dom.production.min.js"}:
            path = vendor_dir() / name
        elif name in {"index.js", "editor.js"}:
            path = plugin_dir() / "dist" / name
        else:
            return JSONResponse({"detail": "Not found"}, status_code=404)
        if not path.is_file():
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(
            path,
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    return app


def main() -> None:
    try:
        settings = settings_from_env()
        raw_port = os.environ.get("METIS_UI_PORT", "").strip()
        port = int(raw_port) if raw_port else None
        allow_public = os.environ.get("METIS_UI_ALLOW_PUBLIC_BIND", "").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        host, chosen_port = resolve_bind(
            os.environ.get("METIS_UI_HOST"), port, allow_public=allow_public
        )
        app = create_app(settings)
    except (MetisAuthConfigError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2) from None
    import uvicorn

    uvicorn.run(app, host=host, port=chosen_port, proxy_headers=False, forwarded_allow_ips="")


if __name__ == "__main__":
    main()
