"""Run `morning_digest deliver` with a paced, 429-aware Discord poster (box wrapper, no repo change).

Discord allows ~5 messages / 5 s per channel; the longer news digest (5 categories, ~12k chars)
is 7-10 chunks, and morning_digest.deliver posts them back-to-back with no retry, so a 429 would
abort the run before the email goes out. This wraps the service's Discord callable: 1.2 s between
posts and up to 3 retries on HTTP 429 (honouring Retry-After). Everything else is unchanged.
Piped into the capture-worker by ~/.hermes/scripts/metis_morning_digest.sh.
THROTTLE_SELFTEST=1: exercise the wrapper with a fake poster; sends nothing, delivers nothing.
"""
import io
import os
import sys
import time
import urllib.error

from personal_assistant_api import morning_digest as md

GAP_SECONDS = 1.2
RETRIES = 3


def paced(post):
    def send(text):
        for attempt in range(RETRIES + 1):
            try:
                post(text)
                time.sleep(GAP_SECONDS)
                return
            except urllib.error.HTTPError as error:
                if error.code != 429 or attempt == RETRIES:
                    raise
                wait = float(error.headers.get("Retry-After") or 2) if error.headers else 2.0
                time.sleep(min(wait, 30) + 0.5)
    return send


_original = md.from_session


def from_session(session, environ):
    service = _original(session, environ)
    if service.discord is not None:
        service.discord = paced(service.discord)
    return service


if os.environ.get("THROTTLE_SELFTEST") == "1":
    calls = []

    def fake(text):
        calls.append(time.monotonic())
        if len(calls) == 2:
            raise urllib.error.HTTPError("u", 429, "Too Many", {"Retry-After": "0.2"}, io.BytesIO())

    send = paced(fake)
    start = time.monotonic()
    for part in ["a", "b", "c"]:
        send(part)
    print(f"selftest ok: {len(calls)} attempts for 3 parts, {time.monotonic() - start:.1f}s")
    sys.exit(0)

md.from_session = from_session
sys.argv = ["personal_assistant_api.morning_digest", "deliver"]
md.main()
