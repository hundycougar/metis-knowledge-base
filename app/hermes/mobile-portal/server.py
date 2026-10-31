#!/usr/bin/env python3
"""Mobile Portal Server for Hermes & Metis Personal Assistant.

Provides mobile APIs for Metis Tasks, Capture, Projects, Knowledge,
Hermes Chat & Sessions, Hermes Files explorer, and PTY Terminal.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import sys
import time
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import httpx
import uvicorn
import websockets

# Add hostinclusion to path if present
HOSTINCLUSION_SRC = "/home/ubuntu/dev/hostinclusion/src"
if HOSTINCLUSION_SRC not in sys.path and Path(HOSTINCLUSION_SRC).exists():
    sys.path.insert(0, HOSTINCLUSION_SRC)

try:
    from hostinclusion.discovery import list_tailscale_peers
    from hostinclusion.capabilities import get_node_info
except ImportError:
    list_tailscale_peers = None
    get_node_info = None

try:
    import ptyprocess
except ImportError:
    ptyprocess = None

app = FastAPI(title="Hermes & Metis Mobile Portal", version="2.0.0")

# The portal can open a shell, so it only answers the owner's tailnet identity, which
# `tailscale serve` sets (and overwrites if spoofed); the server binds 127.0.0.1 so serve
# is the only way in. Writes and websockets must also come from the portal's own origin:
# browsers apply no CORS to websockets, so any page could otherwise open /ws/terminal.
PORTAL_OWNER_LOGIN = os.environ.get("PORTAL_OWNER_LOGIN", "").strip().lower()
PORTAL_ORIGIN = os.environ.get("PORTAL_ORIGIN", "").strip().rstrip("/")


class TailnetOwnerGuard:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
            allowed = bool(PORTAL_OWNER_LOGIN) and (
                headers.get("tailscale-user-login", "").strip().lower() == PORTAL_OWNER_LOGIN
            )
            writes = scope["type"] == "websocket" or scope.get("method") not in ("GET", "HEAD", "OPTIONS")
            origin = headers.get("origin")
            if allowed and writes and origin is not None and origin.rstrip("/") != PORTAL_ORIGIN:
                allowed = False
            if not allowed:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    await send({"type": "http.response.start", "status": 403,
                                "headers": [(b"content-type", b"text/plain")]})
                    await send({"type": "http.response.body", "body": b"forbidden"})
                return
        await self.inner(scope, receive, send)


app.add_middleware(TailnetOwnerGuard)


@app.middleware("http")
async def revalidate_app_shell(request, call_next):
    # Without an explicit Cache-Control, browsers guess a freshness lifetime and can keep
    # serving an old page/app.js after a deploy (the installed app showed the retired Daily tab).
    # no-cache still allows cheap ETag revalidation.
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

def _get_api_server_key() -> str:
    key = os.environ.get("API_SERVER_KEY")
    if key:
        return key
    env_file = Path.home() / ".hermes" / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("API_SERVER_KEY="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return ""


# ─── Metis: the same API and the same UI as the Hermes dashboard ─────────────
# The portal no longer has Metis endpoints of its own. It mounts the personal-assistant plugin's
# router (one code path to the Metis service layer for desktop and phone) and serves the plugin's
# UI on /metis, so Daily, Tasks, Knowledge, People and Travel are the same screens everywhere.
METIS_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "personal-assistant" / "dashboard"
DASHBOARD_ASSETS = Path.home() / ".hermes" / "hermes-agent" / "hermes_cli" / "web_dist" / "assets"
sys.path.insert(0, str(METIS_PLUGIN_DIR))
import plugin_api as metis_plugin  # noqa: E402

app.include_router(metis_plugin.router, prefix="/api/plugins/personal-assistant")

_METIS_ASSETS = {"index.js", "editor.js"}


@app.get("/metis/plugin/{name}")
async def metis_plugin_asset(name: str):
    if name not in _METIS_ASSETS:
        raise HTTPException(404, "not found")
    return FileResponse(METIS_PLUGIN_DIR / "dist" / name, media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})


@app.get("/metis/dashboard.css")
async def metis_dashboard_css():
    """The Hermes dashboard stylesheet the plugin is written against (hashed name per build)."""
    sheets = sorted(DASHBOARD_ASSETS.glob("index-*.css"), key=lambda p: p.stat().st_mtime)
    if not sheets:
        raise HTTPException(404, "dashboard stylesheet not found")
    return FileResponse(sheets[-1], media_type="text/css", headers={"Cache-Control": "no-cache"})


@app.get("/metis")
async def metis_page():
    return FileResponse(STATIC_DIR / "metis.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/hosts")
async def get_hosts():
    peers = []
    if list_tailscale_peers:
        try:
            peer_models = list_tailscale_peers(probe_port=8765)
            peers = [p.model_dump() for p in peer_models]
        except Exception:
            pass

    local_info = {}
    if get_node_info:
        try:
            local_info = get_node_info().model_dump()
        except Exception:
            pass

    return {"peers": peers, "local_info": local_info}


# ─── Hermes Sessions API ───────────────────────────────────────────────────

@app.get("/api/hermes/sessions")
async def get_hermes_sessions(q: str = "", limit: int = 50):
    db_path = Path.home() / ".hermes" / "state.db"
    if not db_path.exists():
        return {"sessions": []}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        if q.strip():
            needle = f"%{q.strip()}%"
            rows = cur.execute(
                """
                SELECT id, title, source, model, message_count,
                       datetime(started_at, 'unixepoch') as started_at,
                       datetime(last_activity_at, 'unixepoch') as last_activity_at
                FROM sessions
                WHERE hidden = 0 AND archived = 0 AND (title LIKE ? OR id LIKE ?)
                ORDER BY last_activity_at DESC NULLS LAST, started_at DESC
                LIMIT ?
                """,
                (needle, needle, limit),
            ).fetchall()
        else:
            rows = cur.execute(
                """
                SELECT id, title, source, model, message_count,
                       datetime(started_at, 'unixepoch') as started_at,
                       datetime(last_activity_at, 'unixepoch') as last_activity_at
                FROM sessions
                WHERE hidden = 0 AND archived = 0
                ORDER BY last_activity_at DESC NULLS LAST, started_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        sessions = [dict(r) for r in rows]
        conn.close()
        return {"sessions": sessions}
    except Exception as e:
        return {"sessions": [], "error": str(e)}


@app.get("/api/hermes/sessions/{session_id}")
async def get_hermes_session_detail(session_id: str):
    db_path = Path.home() / ".hermes" / "state.db"
    if not db_path.exists():
        raise HTTPException(404, "Session database not found")
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        sess_row = cur.execute(
            """
            SELECT id, title, source, model, message_count,
                   datetime(started_at, 'unixepoch') as started_at,
                   datetime(last_activity_at, 'unixepoch') as last_activity_at
            FROM sessions WHERE id = ?
            """,
            (session_id,),
        ).fetchone()
        if not sess_row:
            conn.close()
            raise HTTPException(404, "Session not found")

        msg_rows = cur.execute(
            """
            SELECT id, role, content, tool_name, tool_calls, reasoning,
                   datetime(timestamp, 'unixepoch') as timestamp
            FROM messages
            WHERE session_id = ? AND active = 1
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()
        messages = [dict(m) for m in msg_rows]
        conn.close()
        return {"session": dict(sess_row), "messages": messages}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Error fetching session: {e}")


@app.post("/api/hermes/sessions/new")
async def create_hermes_session(body: Optional[dict] = None):
    title = ((body or {}).get("title") or "New Chat").strip()
    api_key = _get_api_server_key()
    if not api_key:
        raise HTTPException(500, "API_SERVER_KEY is not configured")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(
                "http://127.0.0.1:8642/api/sessions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"title": title},
            )
            if res.status_code in (200, 201):
                data = res.json()
                return data.get("session") or data
            raise HTTPException(res.status_code, f"Failed to create session: {res.text}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Error creating session: {e}")


# ─── Hermes Chat Streaming API ──────────────────────────────────────────────

@app.post("/api/hermes/chat/stream")
async def hermes_chat_stream(request: Request):
    body = await request.json()
    user_msg = (body.get("message") or "").strip()
    session_id = (body.get("session_id") or "").strip()

    if not user_msg:
        raise HTTPException(400, "Message cannot be empty")

    api_key = _get_api_server_key()
    if not api_key:
        raise HTTPException(500, "API_SERVER_KEY is not configured on this host")

    async def event_generator():
        url = "http://127.0.0.1:8642"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        target_session_id = session_id

        # Auto-create session if none exists
        if not target_session_id:
            try:
                async with httpx.AsyncClient(timeout=10) as c:
                    cr = await c.post(
                        f"{url}/api/sessions",
                        headers=headers,
                        json={"title": user_msg[:40]},
                    )
                    if cr.status_code in (200, 201):
                        target_session_id = cr.json().get("session", {}).get("id")
            except Exception:
                pass

        if target_session_id:
            yield f"event: session_info\ndata: {json.dumps({'session_id': target_session_id})}\n\n"
            target_url = f"{url}/api/sessions/{target_session_id}/chat/stream"
            payload = {"message": user_msg}
        else:
            target_url = f"{url}/v1/chat/completions"
            payload = {
                "model": "hermes-agent",
                "messages": [{"role": "user", "content": user_msg}],
                "stream": True,
            }

        try:
            async with httpx.AsyncClient(timeout=180) as client:
                async with client.stream("POST", target_url, headers=headers, json=payload) as resp:
                    if resp.status_code != 200:
                        err_text = await resp.aread()
                        yield f"event: error\ndata: {json.dumps({'error': f'Gateway returned {resp.status_code}: {err_text.decode()}'})}\n\n"
                        return
                    async for line in resp.aiter_lines():
                        if line:
                            yield f"{line}\n"
                        else:
                            yield "\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ─── Hermes Files Explorer API ──────────────────────────────────────────────

_ALLOWED_ROOTS = [
    Path("/home/ubuntu"),
]


def _resolve_safe_path(p: str) -> Path:
    raw = p or "/home/ubuntu"
    target = Path(raw).expanduser().resolve()
    is_allowed = any(str(target).startswith(str(root)) for root in _ALLOWED_ROOTS)
    if not is_allowed:
        raise HTTPException(403, "Access denied: path is outside allowed directories")
    return target


@app.get("/api/hermes/files/list")
async def list_files(path: str = "/home/ubuntu"):
    target = _resolve_safe_path(path)
    if not target.exists():
        raise HTTPException(404, "Directory does not exist")
    if not target.is_dir():
        raise HTTPException(400, "Target is not a directory")

    entries = []
    try:
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            # Skip huge virtual/cache folders
            if item.name in {".git", ".venv", "venv", "__pycache__", "node_modules"}:
                is_dir = True
                entries.append({
                    "name": item.name,
                    "path": str(item),
                    "is_dir": True,
                    "size": 0,
                    "mtime": item.stat().st_mtime if item.exists() else 0,
                    "ext": "",
                    "restricted": True,
                })
                continue

            try:
                is_dir = item.is_dir()
                size = 0 if is_dir else item.stat().st_size
                mtime = item.stat().st_mtime
                ext = item.suffix.lower()
                entries.append({
                    "name": item.name,
                    "path": str(item),
                    "is_dir": is_dir,
                    "size": size,
                    "mtime": mtime,
                    "ext": ext,
                })
            except (OSError, PermissionError):
                continue
    except PermissionError:
        raise HTTPException(403, "Permission denied")

    parent = str(target.parent) if target != Path("/home/ubuntu") else None
    return {
        "current_path": str(target),
        "parent": parent,
        "items": entries[:300],
    }


@app.get("/api/hermes/files/read")
async def read_file_content(path: str):
    target = _resolve_safe_path(path)
    if not target.is_file():
        raise HTTPException(404, "File not found")

    size = target.stat().st_size
    if size > 2 * 1024 * 1024:
        raise HTTPException(400, f"File too large to edit on mobile ({size // 1024} KB)")

    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        return {
            "path": str(target),
            "name": target.name,
            "size": size,
            "content": content,
            "ext": target.suffix.lower(),
        }
    except Exception as e:
        raise HTTPException(500, f"Failed to read file: {e}")


@app.post("/api/hermes/files/write")
async def write_file_content(body: dict):
    target_path = body.get("path")
    content = body.get("content", "")
    if not target_path:
        raise HTTPException(400, "Path is required")
    target = _resolve_safe_path(target_path)
    try:
        target.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(target), "size": len(content.encode())}
    except Exception as e:
        raise HTTPException(500, f"Failed to save file: {e}")


@app.get("/api/hermes/files/download")
async def download_file(path: str):
    target = _resolve_safe_path(path)
    if not target.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(target, filename=target.name)


# ─── Terminal WebSocket Proxy ────────────────────────────────────────────────

@app.websocket("/ws/terminal")
async def terminal_ws(
    client_ws: WebSocket,
    cmd: str = Query(default="shell"),
    host: str = Query(default="localhost"),
    port: int = Query(default=8765),
    rows: int = Query(default=24),
    cols: int = Query(default=80),
):
    await client_ws.accept()

    # Check if target is local or a remote peer
    is_local = host in ("localhost", "127.0.0.1", "personal-assistant-vps", "100.91.231.82")

    if is_local and ptyprocess:
        if cmd == "hermes":
            spawn_args = ["/home/ubuntu/.local/bin/hermes", "--tui"]
        else:
            shell = os.environ.get("SHELL", "/bin/bash")
            spawn_args = [shell, "-l"]

        try:
            pty_proc = ptyprocess.PtyProcessUnicode.spawn(
                spawn_args,
                dimensions=(rows, cols),
                env={**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"},
            )
        except Exception as e:
            await client_ws.send_text(f"\r\n\x1b[31mFailed to spawn terminal: {e}\x1b[0m\r\n")
            await client_ws.close()
            return

        loop = asyncio.get_running_loop()

        async def pty_to_client():
            try:
                while pty_proc.isalive():
                    data = await loop.run_in_executor(None, pty_proc.read, 4096)
                    if not data:
                        break
                    await client_ws.send_text(data)
            except Exception:
                pass

        async def client_to_pty():
            try:
                while True:
                    msg = await client_ws.receive()
                    if msg["type"] == "websocket.disconnect":
                        break
                    if "text" in msg and msg["text"]:
                        text = msg["text"]
                        if text.startswith("\x1b[RESIZE:"):
                            try:
                                dims = text[8:-1].split(";")
                                r, c = int(dims[0]), int(dims[1])
                                pty_proc.setwinsize(r, c)
                            except Exception:
                                pass
                        else:
                            pty_proc.write(text)
            except Exception:
                pass

        t_out = asyncio.create_task(pty_to_client())
        t_in = asyncio.create_task(client_to_pty())

        done, pending = await asyncio.wait([t_out, t_in], return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        if pty_proc.isalive():
            pty_proc.terminate(force=True)

    else:
        # Connect to HostInclusion remote daemon WebSocket
        target_url = f"ws://{host}:{port}/api/v1/terminal/ws?rows={rows}&cols={cols}"
        try:
            async with websockets.connect(target_url, ping_interval=20, ping_timeout=20) as target_ws:
                async def client_to_target():
                    try:
                        while True:
                            msg = await client_ws.receive()
                            if msg["type"] == "websocket.disconnect":
                                break
                            if "bytes" in msg and msg["bytes"]:
                                await target_ws.send(msg["bytes"])
                            elif "text" in msg and msg["text"]:
                                await target_ws.send(msg["text"])
                    except Exception:
                        pass

                async def target_to_client():
                    try:
                        async for message in target_ws:
                            if isinstance(message, bytes):
                                await client_ws.send_bytes(message)
                            else:
                                await client_ws.send_text(message)
                    except Exception:
                        pass

                t_in = asyncio.create_task(client_to_target())
                t_out = asyncio.create_task(target_to_client())

                done, pending = await asyncio.wait([t_in, t_out], return_when=asyncio.FIRST_COMPLETED)
                for t in pending:
                    t.cancel()
        except Exception as e:
            try:
                await client_ws.send_text(f"\r\n\x1b[31mConnection failed to host {host}:{port}: {e}\x1b[0m\r\n")
            except Exception:
                pass


# ─── PWA & Static files ─────────────────────────────────────────────────────

@app.get("/manifest.json")
async def manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker():
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/")
@app.head("/")
async def root():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 9120))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"Starting Hermes & Metis Mobile Portal on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
