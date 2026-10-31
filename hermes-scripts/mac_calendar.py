#!/usr/bin/env python3
"""Mac Calendar Fetcher via HostInclusion Daemon over Tailscale.

Queries macOS EventKit on node US-LK4FRQ7NQ2 (100.111.206.3:8765)
for Exchange / work meetings on a target date.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import urllib.request
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

MAC_HOST = "100.111.206.3"
MAC_PORT = 8765
CENTRAL_TZ = ZoneInfo("America/Chicago")

SWIFT_FETCHER = """import Foundation
import EventKit

let targetDateStr = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : ""
let store = EKEventStore()
let sema = DispatchSemaphore(value: 0)

store.requestFullAccessToEvents { granted, err in
    if !granted {
        sema.signal()
        return
    }
    let df = DateFormatter()
    df.dateFormat = "yyyy-MM-dd"
    df.timeZone = TimeZone(identifier: "America/Chicago")
    
    let targetDate: Date
    if !targetDateStr.isEmpty, let d = df.date(from: targetDateStr) {
        targetDate = d
    } else {
        targetDate = Date()
    }
    
    var cal = Calendar(identifier: .gregorian)
    cal.timeZone = TimeZone(identifier: "America/Chicago")!
    let startOfDay = cal.startOfDay(for: targetDate)
    let endOfDay = cal.date(byAdding: .day, value: 1, to: startOfDay)!
    
    let pred = store.predicateForEvents(withStart: startOfDay, end: endOfDay, calendars: nil)
    let events = store.events(matching: pred)
    
    var out: [[String: Any]] = []
    let iso = ISO8601DateFormatter()
    for ev in events {
        // Filter out multiday background bridges (e.g. year-long monitoring bridges)
        let dur = ev.endDate.timeIntervalSince(ev.startDate)
        if dur > 16 * 3600 {
            continue
        }
        
        let srcTitle = ev.calendar.source.title
        // Mark work events
        let isWork = (srcTitle.lowercased() == "exchange" || ev.calendar.title.lowercased().contains("work"))
        
        out.append([
            "title": ev.title ?? "",
            "start": iso.string(from: ev.startDate),
            "end": iso.string(from: ev.endDate),
            "calendar": ev.calendar.title,
            "source": srcTitle,
            "is_work": isWork
        ])
    }
    if let data = try? JSONSerialization.data(withJSONObject: out, options: []),
       let jsonStr = String(data: data, encoding: .utf8) {
        print("===JSON_START===")
        print(jsonStr)
        print("===JSON_END===")
    }
    sema.signal()
}
sema.wait()
"""


async def _run_session_command(command: str, timeout: float = 15.0) -> str:
    """Create a session on the Mac daemon, connect via websocket, read output, and close."""
    import websockets

    req_data = json.dumps({
        "command": ["/bin/zsh", "-c", f"{command}; sleep 5"],
        "rows": 24,
        "cols": 120,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"http://{MAC_HOST}:{MAC_PORT}/api/v1/terminal/sessions",
        data=req_data,
        headers={"Content-Type": "application/json"},
    )

    loop = asyncio.get_running_loop()
    try:
        resp = await loop.run_in_executor(None, lambda: urllib.request.urlopen(req, timeout=5))
        session_info = json.loads(resp.read().decode())
        session_id = session_info.get("session_id")
    except Exception as e:
        raise RuntimeError(f"HostInclusion daemon unreachable on {MAC_HOST}:{MAC_PORT}: {e}")

    ws_url = f"ws://{MAC_HOST}:{MAC_PORT}/api/v1/terminal/ws/{session_id}"
    buf = ""
    try:
        async with websockets.connect(ws_url) as ws:
            while True:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    if isinstance(msg, bytes):
                        msg = msg.decode("utf-8", errors="ignore")
                    buf += msg
                    if "===JSON_END===" in buf:
                        break
                except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosed):
                    break
    finally:
        try:
            del_req = urllib.request.Request(
                f"http://{MAC_HOST}:{MAC_PORT}/api/v1/terminal/sessions/{session_id}",
                method="DELETE",
            )
            await loop.run_in_executor(None, lambda: urllib.request.urlopen(del_req, timeout=2))
        except Exception:
            pass

    return buf.strip()


async def fetch_mac_events(target_date: Optional[date] = None) -> Dict[str, Any]:
    """Fetch work calendar events for target_date (defaults to today)."""
    if target_date is None:
        target_date = datetime.now(CENTRAL_TZ).date()
    target_str = target_date.isoformat()

    # Step 1: Health check daemon
    try:
        health_req = urllib.request.Request(
            f"http://{MAC_HOST}:{MAC_PORT}/api/v1/info",
            headers={"User-Agent": "HermesDailyView/1.0"},
        )
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(None, lambda: urllib.request.urlopen(health_req, timeout=3))
        if resp.status != 200:
            return {"status": "unreachable", "events": [], "error": f"HTTP {resp.status}"}
    except Exception as e:
        return {"status": "unreachable", "events": [], "error": str(e)}

    # Step 2: Write swift fetcher if needed & execute
    import base64
    b64 = base64.b64encode(SWIFT_FETCHER.encode("utf-8")).decode("ascii")
    cmd = f"echo '{b64}' | base64 -d > ~/.hermes_cal_fetch.swift && swift ~/.hermes_cal_fetch.swift {target_str}"

    try:
        raw_output = await _run_session_command(cmd, timeout=12.0)
        m = re.search(r"===JSON_START===\s*(.*?)\s*===JSON_END===", raw_output, re.DOTALL)
        if not m:
            return {"status": "error", "events": [], "error": "No JSON output found from Mac"}
        
        parsed = json.loads(m.group(1).strip())
        work_events = [ev for ev in parsed if ev.get("is_work")]
        work_events.sort(key=lambda x: x.get("start", ""))
        return {"status": "ok", "events": work_events, "error": None}
    except Exception as e:
        return {"status": "error", "events": [], "error": str(e)}


def fetch_mac_events_sync(target_date: Optional[date] = None) -> Dict[str, Any]:
    """Synchronous wrapper for use in daily_view.py."""
    return asyncio.run(fetch_mac_events(target_date))


if __name__ == "__main__":
    t_date = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    res = fetch_mac_events_sync(t_date)
    print(f"Status: {res['status']}, Event count: {len(res['events'])}")
    for ev in res["events"]:
        print(f"  - {ev['start']} to {ev['end']} | {ev['title']}")
