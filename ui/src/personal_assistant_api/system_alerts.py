"""Machine-health alerts from Beszel (hub on the VPS, agents on the VPS and the owner's desktop).

Beszel posts each alert through its Shoutrrr ``generic`` notifier with ``template=json``:
``{"title": ..., "message": "<text>\\n\\n<link to the system in Beszel>"}``. Each one becomes a
``system-alert`` nudge, so mute, novelty, the daily budget and phone/Discord delivery apply as for
every other proactive feature. A system going down or a container turning unhealthy (titles carry
a red circle) is urgent; threshold crossings and recoveries wait for the next delivery slot.

The watchdog (``hermes/scripts/stack_healthcheck.py``) sends its own findings, such as images
built before the latest ``apps/api`` commit, to the same feature.
"""

from __future__ import annotations

import re

from personal_assistant_api.nudges import NudgeService

FEATURE = "system-alert"
_URGENT = re.compile(r"\U0001F534|\bis down\b|\bunhealthy\b", re.IGNORECASE)
_EMOJI = re.compile(r"[☀-➿\U0001F300-\U0001FAFF️]")


def parse(title: str, message: str) -> dict[str, object]:
    """Beszel's title/message to nudge fields: the trailing link moves to ``link``."""
    text = message.strip()
    link = None
    head, _, last = text.rpartition("\n")
    if last.strip().startswith(("http://", "https://")):
        link, text = last.strip(), head.strip()
    clean = " ".join(_EMOJI.sub("", title).split())
    return {
        "dedupe_key": clean.lower(),
        "title": clean,
        "body": text,
        "link": link,
        "urgent": bool(_URGENT.search(title)),
    }


def record(service: NudgeService, title: str, message: str) -> dict[str, object]:
    return service.enqueue(FEATURE, **parse(title, message))
