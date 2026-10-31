"""Offline tests for the Metis Discord bot. Never posts to Discord, never writes to Metis.

  .venv/bin/python test_harness.py unit            # triage parser/mapper on the real digest renderer output
  .venv/bin/python test_harness.py triage-dry      # simple + override replies against live proposals (read-only)
  .venv/bin/python test_harness.py note-dry IMG    # transcription via Claude, read-only Metis, no create
  .venv/bin/python test_harness.py chat-dry "q"    # chat answer via Claude, read-only Metis
"""
import asyncio, sys
from pathlib import Path
import triage
import bot

DIGEST = Path("/tmp/digest_real.txt").read_text()
# How run-job.sh posts it: header line + body, possibly split into chunks.
POSTED = ["Cronjob Response: metis-inbox-digest\n-------------\n\n" + DIGEST.split("3. ")[0],
          "3. " + DIGEST.split("3. ", 1)[1]]
FAKE = [{"id": f"p{i}", "action": a, "proposed": {"title": t}} for i, (a, t) in enumerate([
    ("NOTE", "Amazon Connect contact lens pricing notes"),   # #1 already handled -> order shifted
    ("REFERENCE", "Kubernetes 1.36 release notes"),
    ("DISCARD", "Newsletter promo"),
    ("TASK", "Something captured after the digest")], 1)]

def unit():
    ok = True
    def check(name, got, want):
        nonlocal ok
        good = got == want
        ok &= good
        print(("PASS" if good else "FAIL"), name, "->", got if not good else "")
    d = triage.parse_digest(["older chatter", *POSTED])
    check("digest parsed", d, {1: ("TASK", "Call Dale about the SLA estimate"),
          2: ("NOTE", "Amazon Connect contact lens pricing notes"),
          3: ("REFERENCE", "Kubernetes 1.36 release notes"), 4: ("DISCARD", "Newsletter promo")})
    check("approve 1 3, reject 4", triage.parse_simple("approve 1 3, reject 4"),
          [("approve", 1), ("approve", 3), ("reject", 4)])
    check("Approve 2-3 and 4.", triage.parse_simple("Approve 2-3 and 4."),
          [("approve", 2), ("approve", 3), ("approve", 4)])
    check("approve all", triage.parse_simple("approve all"), [("approve", "all")])
    check("override -> Claude", triage.parse_simple("approve 1 3, 2 as note due friday, reject 4"), None)
    check("conflict -> Claude", triage.parse_simple("approve 1, reject 1"), None)
    check("not triage", triage.parse_simple("what's on my calendar"), None)
    check("looks_like_triage", triage.looks_like_triage("Reject 2"), True)
    acts, probs = triage.resolve([("approve", 1), ("approve", 3), ("reject", 4)], FAKE, d)
    check("resolve by title after shift", [(v, n, p["id"]) for v, n, p in acts],
          [("approve", 3, "p2"), ("reject", 4, "p3")])
    check("handled item reported", len(probs) == 1 and "no longer pending" in probs[0], True)
    acts, probs = triage.resolve([("approve", 2)], FAKE, None)
    check("no digest -> live order", [(n, p["id"]) for _, n, p in acts], [(2, "p2")])
    acts, probs = triage.resolve([("reject", "all")], FAKE, d)
    check("all -> digest items only", [p["id"] for _, _, p in acts], ["p1", "p2", "p3"])
    print("ALL PASS" if ok else "SOME FAILED")
    return ok

async def triage_dry():
    for reply in ("approve 1 3, reject 4", "approve 1 3, 2 as note due friday, reject 4"):
        print(f"=== {reply!r}")
        print(await bot.handle_triage(reply, ["chatter", *POSTED], dry_run=True))

async def note_dry(img):
    data = Path(img).read_bytes()
    mt = "image/png" if img.endswith(".png") else "image/jpeg"
    print(await bot.handle_note([("/home/box/notes/attachments/TEST_ONLY_not_saved" + Path(img).suffix, data, mt)],
                                "", dry_run=True))

async def chat_dry(q):
    print(await bot.handle_chat(q, bot.Memory().get("test-dry"), dry_run=True))

if __name__ == "__main__":
    bot.STATE.mkdir(exist_ok=True); bot.WORK.mkdir(exist_ok=True); bot.write_mcp_configs()
    cmd = sys.argv[1]
    if cmd == "unit": sys.exit(0 if unit() else 1)
    if cmd == "triage-dry": asyncio.run(triage_dry())
    if cmd == "note-dry": asyncio.run(note_dry(sys.argv[2]))
    if cmd == "chat-dry": asyncio.run(chat_dry(sys.argv[2]))
