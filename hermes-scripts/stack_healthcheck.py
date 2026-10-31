#!/usr/bin/env python3
"""stack_healthcheck.py — Automated health check & self-healing for Metis + Hermes dashboard plugins.

Checks:
1. Metis Docker containers (api, worker, postgres, neo4j, web, caddy).
   - Auto-recovers with `docker compose up -d` if any service is down/exited.
2. PostgreSQL connectivity via `pg_isready`.
3. Metis API readiness via /health and /ready endpoints.
4. Hermes Dashboard (hermes-serve) service & plugin availability.
5. Stale images: the shared Python image was built before the latest apps/api commit.
   Reported once per commit as a Metis system-alert nudge (machine alerts come from Beszel).

Can be run standalone, via Hermes cron, or via a systemd timer.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Paths
HOME = Path.home()
HERMES_DIR = HOME / ".hermes"
LOG_DIR = HERMES_DIR / "logs"
LOG_FILE = LOG_DIR / "stack_healthcheck.log"
METIS_REPO = HOME / "personal-assistant-design"
COMPOSE_FILE = METIS_REPO / "compose.yaml"
PROD_COMPOSE_FILE = METIS_REPO / "infra" / "docker" / "compose.production.yaml"
ENV_FILE = METIS_REPO / ".env.production"

# Dashboard config
DASHBOARD_URL = "http://100.113.69.27:9119"
REQUIRED_PLUGINS = {"personal-assistant"}
# caddy/web retired (ADR-010; tailnet-only) and profile-gated; capture-worker and embedder
# added so real outages are caught.
REQUIRED_CONTAINERS = ["postgres", "neo4j", "api", "worker", "capture-worker", "embedder"]
# One image for every Python service (compose.yaml). A commit this long after the build means
# the deploy was skipped; younger commits may still be mid-deploy.
PYTHON_IMAGE = "personal-assistant-design-python:latest"
STALE_BUILD_GRACE = timedelta(minutes=10)
STALE_COMMIT_AGE = timedelta(hours=1)
STALE_STATE_FILE = LOG_DIR / "stack_healthcheck.stale_commit"

# Logging setup
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("stack_healthcheck")


def run_cmd(cmd: list[str], cwd: Path | None = None, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def check_metis_containers() -> tuple[bool, list[str]]:
    """Check Metis compose services. Returns (is_healthy, list_of_issues)."""
    issues: list[str] = []
    if not COMPOSE_FILE.exists() or not ENV_FILE.exists():
        return False, ["Metis compose files or .env.production missing"]

    cmd = [
        "docker", "compose",
        "--env-file", str(ENV_FILE),
        "-f", str(COMPOSE_FILE),
        "-f", str(PROD_COMPOSE_FILE),
        "ps", "--format", "json",
    ]
    res = run_cmd(cmd, cwd=METIS_REPO, timeout=30)
    if res.returncode != 0:
        return False, [f"docker compose ps failed: {res.stderr.strip()}"]

    running_services: dict[str, dict] = {}
    for line in res.stdout.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            info = json.loads(line)
            svc = info.get("Service")
            if svc:
                running_services[svc] = info
        except json.JSONDecodeError:
            continue

    for svc in REQUIRED_CONTAINERS:
        if svc not in running_services:
            issues.append(f"Service '{svc}' is not running (absent)")
            continue
        state = running_services[svc].get("State", "").lower()
        health = running_services[svc].get("Health", "").lower()
        if state != "running":
            issues.append(f"Service '{svc}' state is '{state}'")
        elif health in ("unhealthy",):
            issues.append(f"Service '{svc}' health is '{health}'")

    return (len(issues) == 0, issues)


def recover_metis_stack() -> bool:
    """Run docker compose up -d to bring up missing Metis containers."""
    logger.warning("Attempting automatic recovery of Metis stack...")
    cmd = [
        "docker", "compose",
        "--env-file", str(ENV_FILE),
        "-f", str(COMPOSE_FILE),
        "-f", str(PROD_COMPOSE_FILE),
        "up", "-d",
    ]
    res = run_cmd(cmd, cwd=METIS_REPO, timeout=120)
    if res.returncode == 0:
        logger.info("Metis stack recovery completed successfully.")
        return True
    else:
        logger.error("Metis stack recovery failed: %s", res.stderr.strip())
        return False


def check_postgres() -> tuple[bool, str]:
    """Verify PostgreSQL is accepting connections."""
    res = run_cmd(["docker", "exec", "personal-assistant-design-postgres-1", "pg_isready"], timeout=10)
    if res.returncode == 0:
        return True, "accepting connections"
    return False, res.stderr.strip() or res.stdout.strip() or "pg_isready failed"


def check_metis_api() -> tuple[bool, str]:
    """Verify Metis API inside container responds to /ready."""
    code = (
        "import urllib.request, json; "
        "req = urllib.request.Request('http://localhost:8000/ready'); "
        "res = urllib.request.urlopen(req, timeout=5); "
        "print(res.status)"
    )
    res = run_cmd(["docker", "exec", "personal-assistant-design-api-1", "python3", "-c", code], timeout=10)
    if res.returncode == 0 and "200" in res.stdout:
        return True, "API ready"
    return False, res.stderr.strip() or res.stdout.strip() or "API not ready"


def check_hermes_dashboard() -> tuple[bool, list[str]]:
    """Verify Hermes dashboard service and critical plugins."""
    issues: list[str] = []

    # BOX: no systemd on noodle. The dashboard is a plain process started by
    # /home/box/metis/bin/start-dashboard.sh; restart it if it is gone.
    res = run_cmd(["pgrep", "-f", "hermes dashboard --host 100.113.69.27 --port 9119"], timeout=10)
    if res.returncode != 0:
        # SERVER (2026-10-26): systemd unit hermes-dashboard.service restarts it.
        issues.append("hermes dashboard process was not running (systemd restarts it)")
        return False, issues

    # Check plugin endpoint
    try:
        req = urllib.request.Request(f"{DASHBOARD_URL}/api/dashboard/plugins")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            active_names = {p.get("name") for p in data if isinstance(p, dict)}
            for rp in REQUIRED_PLUGINS:
                if rp not in active_names:
                    issues.append(f"Dashboard plugin '{rp}' is not loaded")
    except Exception as e:
        issues.append(f"Failed to query {DASHBOARD_URL}/api/dashboard/plugins: {e}")

    return (len(issues) == 0, issues)


# BOX: long-running host processes (no systemd on noodle): (pgrep pattern, start script, opt-out file).
# SERVER (2026-10-26): agent runner stays on the box, Discord bot retired -> nothing to watch here.
BOX_DAEMONS: list = []


def check_box_daemons() -> tuple[bool, list[str]]:
    """Restart the agent runner / Discord bot when their process is gone."""
    issues: list[str] = []
    for pattern, start, disabled in BOX_DAEMONS:
        if disabled is not None and disabled.exists():
            continue
        if run_cmd(["pgrep", "-f", pattern], timeout=10).returncode != 0:
            run_cmd([start], timeout=30)
            issues.append(f"{Path(start).stem.removeprefix('start-')} was not running (restart attempted)")
    return (len(issues) == 0, issues)


def check_stale_images(now: datetime) -> str | None:
    """Commit sha when the image predates an apps/api commit older than STALE_COMMIT_AGE."""
    res = run_cmd(["docker", "image", "inspect", "-f", "{{.Created}}", PYTHON_IMAGE], timeout=10)
    if res.returncode != 0:
        return None
    built = datetime.fromisoformat(res.stdout.strip()[:19]).replace(tzinfo=timezone.utc)
    log = run_cmd(["git", "log", "-1", "--format=%H %cI %s", "--", "apps/api"], cwd=METIS_REPO)
    if log.returncode != 0 or not log.stdout.strip():
        return None
    sha, committed_at, subject = (log.stdout.strip().split(" ", 2) + [""])[:3]
    committed = datetime.fromisoformat(committed_at)
    if committed <= built + STALE_BUILD_GRACE or now - committed < STALE_COMMIT_AGE:
        return None
    logger.warning("Images built %s predate apps/api commit %s (%s)", built, sha[:7], subject)
    return f"{sha[:7]} ({subject}); images built {built:%Y-%m-%d %H:%M} UTC"


def report_stale_images(detail: str) -> None:
    """Nudge once per commit; the watchdog runs every 10 min and nudges wait for a slot."""
    if STALE_STATE_FILE.exists() and STALE_STATE_FILE.read_text().strip() == detail:
        return
    payload = {
        "feature": "system-alert",
        "dedupe_key": "stale-images",
        "title": "Metis images are behind git HEAD",
        "body": f"apps/api changed in {detail}. Rebuild: compose build api && compose up -d.",
        "urgent": False,
    }
    res = subprocess.run(
        ["docker", "exec", "-i", "personal-assistant-design-capture-worker-1", "uv", "run",
         "--no-sync", "python", "-W", "ignore", "-m", "personal_assistant_api.nudges", "enqueue"],
        input=json.dumps(payload), capture_output=True, text=True, timeout=60, check=False,
    )
    if res.returncode == 0:
        STALE_STATE_FILE.write_text(detail)
    else:
        logger.error("Could not enqueue the stale-image nudge: %s", res.stderr.strip()[-300:])


def run_healthcheck(auto_heal: bool = True, quiet: bool = False) -> int:
    timestamp = datetime.now(timezone.utc).isoformat()
    logger.info("=== Starting Stack Health Check [%s] ===", timestamp)
    overall_ok = True
    recovered_any = False

    # 1. Metis Containers
    ok, container_issues = check_metis_containers()
    if not ok:
        logger.warning("Metis container issues detected: %s", ", ".join(container_issues))
        if auto_heal:
            recovered = recover_metis_stack()
            if recovered:
                recovered_any = True
                # Re-verify after recovery
                ok, container_issues = check_metis_containers()
                if not ok:
                    logger.error("Still unhealthy after recovery: %s", ", ".join(container_issues))
                    overall_ok = False
            else:
                overall_ok = False
        else:
            overall_ok = False
    else:
        logger.info("Metis containers: all running and healthy.")

    # 2. Postgres
    pg_ok, pg_msg = check_postgres()
    if not pg_ok:
        logger.error("Postgres check failed: %s", pg_msg)
        overall_ok = False
    else:
        logger.info("Postgres: %s.", pg_msg)

    # 3. Metis API
    api_ok, api_msg = check_metis_api()
    if not api_ok:
        logger.error("Metis API check failed: %s", api_msg)
        overall_ok = False
    else:
        logger.info("Metis API: %s.", api_msg)

    # 4. Hermes Dashboard & Plugins
    dash_ok, dash_issues = check_hermes_dashboard()
    if not dash_ok:
        logger.warning("Hermes dashboard issues: %s", ", ".join(dash_issues))
        overall_ok = False
    else:
        logger.info("Hermes dashboard & plugins: healthy.")

    # 4b. Box daemons (agent runner, Discord bot)
    box_ok, box_issues = check_box_daemons()
    if not box_ok:
        logger.warning("Box daemon issues: %s", ", ".join(box_issues))
        overall_ok = False
    else:
        logger.info("Box daemons (agent runner, Discord bot): running.")

    # 5. Stale images (informational: nudges, never fails the run)
    stale = check_stale_images(datetime.now(timezone.utc))
    if stale:
        report_stale_images(stale)

    if overall_ok:
        logger.info("=== All checks passed ===")
        if quiet and not recovered_any:
            # Under quiet mode, print nothing on clean runs so watchdog cron remains silent
            pass
        elif recovered_any:
            print(f"⚠️ Metis stack recovered automatically at {timestamp}. All services now healthy.")
        return 0
    else:
        logger.error("=== Health check completed with failures ===")
        print(f"🚨 Stack Health Check FAILED at {timestamp}: Metis/Dashboard services require attention. Check ~/.hermes/logs/stack_healthcheck.log")
        return 1


if __name__ == "__main__":
    auto_heal = "--no-heal" not in sys.argv
    quiet = "--quiet" in sys.argv or "--watchdog" in sys.argv
    if quiet:
        # Silence console logging on quiet/watchdog mode
        for h in list(logging.getLogger().handlers):
            if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
                logging.getLogger().removeHandler(h)
    sys.exit(run_healthcheck(auto_heal=auto_heal, quiet=quiet))
