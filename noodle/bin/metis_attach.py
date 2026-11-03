#!/usr/bin/env python3
"""Attach an image file from the box to a Metis knowledge note (assistant.knowledge.attach).

Usage: metis_attach.py <document_id> <file_path> [--actor X] [--scratch] [--content-type T]
                       [--filename NAME]
  --actor     audit actor id (HERMES_MCP_ACTOR_ID); default: noodle
  --scratch   use the scratch DB assistant_groomtest instead of prod (S3 bucket is the same;
              objects are content-addressed, so this only ever adds an object)
PNG, JPEG, GIF or WebP only (checked by magic bytes, here and on the server), max 10 MB.
Prints {attachment_id, document_id, filename, content_type, size_bytes, sha256, deduplicated}.
Re-running with the same file is safe: it returns the existing attachment (deduplicated: true).
Transport: newline-delimited JSON-RPC over stdio MCP via metis-remote-prod.sh (override the
transport script with METIS_REMOTE=/path, used only for testing a candidate image).
"""
import argparse, base64, json, os, re, subprocess, sys, threading

MAX_BYTES = 10 * 1024 * 1024
TIMEOUT = 300
MAGIC = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))
SCRATCH = ['--entrypoint', 'sh', 'mcp', '-c',
           'case "$DATABASE_URL" in */assistant) ;; *) echo "unexpected DATABASE_URL shape" >&2; exit 9;; esac; '
           'export DATABASE_URL="${DATABASE_URL%/assistant}/assistant_groomtest"; '
           'exec uv run --no-sync python -m personal_assistant_api.mcp_server']


def is_image(data: bytes) -> bool:
    return any(data.startswith(m) for m, _ in MAGIC) or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")


def main() -> int:
    ap = argparse.ArgumentParser(description="Attach an image to a Metis knowledge note")
    ap.add_argument("document_id")
    ap.add_argument("file_path")
    ap.add_argument("--actor", default="noodle")
    ap.add_argument("--scratch", action="store_true")
    ap.add_argument("--content-type")
    ap.add_argument("--filename")
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", a.actor):
        sys.exit("metis_attach: --actor must be 1-64 chars of [A-Za-z0-9_.-]")
    with open(a.file_path, "rb") as fh:
        data = fh.read(MAX_BYTES + 1)
    if not data:
        sys.exit("metis_attach: file is empty")
    if len(data) > MAX_BYTES:
        sys.exit("metis_attach: file exceeds 10 MB")
    if not is_image(data):
        sys.exit("metis_attach: only PNG, JPEG, GIF and WebP images can be attached")
    args = {"document_id": a.document_id, "filename": a.filename or os.path.basename(a.file_path),
            "content_base64": base64.b64encode(data).decode("ascii")}
    if a.content_type:
        args["content_type"] = a.content_type
    remote = os.environ.get("METIS_REMOTE", "/home/box/metis/bin/metis-remote-prod.sh")
    cmd = [remote, "--profile", "mcp", "run", "--rm", "--no-deps", "-T",
           "-e", f"HERMES_MCP_ACTOR_ID={a.actor}"] + (SCRATCH if a.scratch else ["mcp"])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
                            text=True, bufsize=1)
    timer = threading.Timer(TIMEOUT, proc.kill); timer.start()
    def send(msg): proc.stdin.write(json.dumps(msg) + "\n"); proc.stdin.flush()
    def recv(want_id):
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("{"):
                msg = json.loads(line)
                if msg.get("id") == want_id:
                    return msg
        raise RuntimeError("MCP server closed stdout before replying")
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "metis-attach", "version": "1"}}})
        init = recv(1)
        if "error" in init:
            raise RuntimeError(f"initialize failed: {init['error']}")
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": "assistant.knowledge.attach", "arguments": args}})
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
        print(f"metis_attach: {exc}", file=sys.stderr)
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
