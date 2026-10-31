#!/usr/bin/env python3
"""Push upcoming calendar events into Metis (Hermes script-only cron, no model).

Sources, reusing the existing fetchers: personal Google Calendar (google-workspace skill,
james@dolence.org) for 7 days, and work Exchange from the Mac (mac_calendar.py via
HostInclusion) for 3 days. Each source's window is replaced in Metis, so cancellations drop
out. Silent on success and when the Mac is offline (normal); prints only real errors.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))

TZ = ZoneInfo("America/Chicago")
ENV_FILE = Path.home() / "personal-assistant-design" / ".env.production"
VENV_PY = "/home/ubuntu/.hermes/hermes-agent/venv/bin/python3"
GOOGLE_SCRIPT = "/home/ubuntu/.hermes/skills/productivity/google-workspace/scripts/google_api.py"
API = "http://127.0.0.1:18000/agent/v1/calendar/sync"


def token() -> str:
    for line in ENV_FILE.read_text().splitlines():
        if line.startswith("AGENT_RUNNER_TOKEN="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("AGENT_RUNNER_TOKEN missing")


def push(source: str, start: datetime, end: datetime, events: list[dict]) -> None:
    body = {"source": source, "window_start": start.isoformat(), "window_end": end.isoformat(), "events": events}
    request = urllib.request.Request(
        API, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token()}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        response.read()


def google_events(start: datetime, end: datetime) -> list[dict]:
    out = subprocess.run(
        [VENV_PY, GOOGLE_SCRIPT, "calendar", "list", "--start", start.isoformat(), "--end", end.isoformat()],
        capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL,
    )
    if out.returncode != 0:
        raise RuntimeError(f"google calendar: {out.stderr.strip()[-300:]}")
    events = json.loads(out.stdout.strip() or "[]")
    normalized = []
    for event in events if isinstance(events, list) else []:
        begin, finish = event.get("start"), event.get("end")
        if isinstance(begin, dict):
            begin = begin.get("dateTime") or begin.get("date")
        if isinstance(finish, dict):
            finish = finish.get("dateTime") or finish.get("date")
        if begin and finish:
            normalized.append({
                "id": event.get("id"), "title": event.get("summary") or event.get("title") or "(no title)",
                "start": begin, "end": finish, "is_work": False, "calendar": "Google",
                "location": event.get("location"),
                "attendees": [a.get("email") for a in event.get("attendees") or [] if a.get("email")],
            })
    return normalized


def main() -> None:
    today = datetime.now(TZ).date()
    start = datetime.combine(today, time.min, tzinfo=TZ)
    errors = []
    try:
        end = start + timedelta(days=7)
        push("google", start, end, google_events(start, end))
    except Exception as error:  # noqa: BLE001 - report, keep going
        errors.append(f"google: {type(error).__name__}: {error}"[:300])
    try:
        from mac_calendar import fetch_mac_events_sync

        work, reachable = [], True
        for offset in range(3):
            result = fetch_mac_events_sync(today + timedelta(days=offset))
            if result.get("status") != "ok":
                reachable = False  # Mac asleep/offline: keep the last synced copy
                break
            work.extend({**e, "is_work": True} for e in result.get("events") or [])
        if reachable:
            push("work", start, start + timedelta(days=3), work)
    except Exception as error:  # noqa: BLE001
        errors.append(f"work: {type(error).__name__}: {error}"[:300])
    if errors:
        print("⚠️ Metis calendar sync: " + " | ".join(errors))


if __name__ == "__main__":
    main()
