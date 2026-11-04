#!/usr/bin/env python3
"""Call one tool on the Metis stdio MCP server (the same server Hermes used).

Spawns `prod.sh --profile mcp run --rm --no-deps -T mcp` (personal_assistant_api.mcp_server over
stdio; no network auth, access = docker on this box, actor = HERMES_MCP_ACTOR_ID) and speaks
newline-delimited JSON-RPC. Usage: metis_mcp_call.py <tool> '<json-args>' | --list
Prints the tool's structured result as JSON; exits non-zero on any error.
"""
import json, subprocess, sys, threading

CMD = ["ssh", "metis-box", "/home/box/metis/manual-metrics-20261104/groomtest.sh x -i -e HERMES_MCP_ACTOR_ID=groomtest-probe -e OWNER_TIMEZONE=America/Chicago -e ACTIVITY_IMPORT_DIR=/imports/samsung personal-assistant-design-python:manual-metrics-20261104 uv run --no-sync python -m personal_assistant_api.mcp_server"]
TIMEOUT = 180

def main() -> int:
    if len(sys.argv) < 2:
        sys.exit("usage: metis_mcp_call.py <tool> '<json-args>' | --list")
    proc = subprocess.Popen(CMD, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
                            text=True, bufsize=1)
    timer = threading.Timer(TIMEOUT, proc.kill); timer.start()
    def send(msg): proc.stdin.write(json.dumps(msg) + "\n"); proc.stdin.flush()
    def recv(want_id):
        for line in proc.stdout:
            line = line.strip()
            if not line.startswith("{"):
                continue
            msg = json.loads(line)
            if msg.get("id") == want_id:
                return msg
        raise RuntimeError("MCP server closed stdout before replying")
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "metis-cron", "version": "1"}}})
        init = recv(1)
        if "error" in init:
            raise RuntimeError(f"initialize failed: {init['error']}")
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        if sys.argv[1] == "--list":
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            res = recv(2)
            print(json.dumps([t["name"] for t in res["result"]["tools"]]))
            return 0
        args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": sys.argv[1], "arguments": args}})
        res = recv(2)
        if "error" in res:
            raise RuntimeError(f"tool error: {res['error']}")
        result = res["result"]
        if result.get("isError"):
            text = " ".join(c.get("text", "") for c in result.get("content", []))
            raise RuntimeError(f"tool returned error: {text[:500]}")
        out = result.get("structuredContent")
        if out is None:
            out = [c.get("text") for c in result.get("content", [])]
        print(json.dumps(out, default=str))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"metis_mcp_call: {exc}", file=sys.stderr)
        return 1
    finally:
        timer.cancel()
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()

if __name__ == "__main__":
    sys.exit(main())
