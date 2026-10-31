#!/bin/bash
# Post stdin to Discord #digests as the Metis bot via the capture-worker's discord_poster
# (same code run-job.sh used inline before 2026-10-26). Runs on the Metis server; the box calls it
# over SSH: printf '%s' "$msg" | ssh -T metis-box /home/box/metis/bin/discord_post.sh
exec docker exec -i personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore -c '
import os, sys
from personal_assistant_api.nudges import discord_poster
post = discord_poster(os.environ)
text = sys.stdin.read()
if post is None: sys.exit("discord not configured")
chunk = ""
for line in text.splitlines(keepends=True):
    while len(line) > 1900:
        if chunk: post(chunk); chunk = ""
        post(line[:1900]); line = line[1900:]
    if len(chunk) + len(line) > 1900: post(chunk); chunk = ""
    chunk += line
if chunk.strip(): post(chunk)
'
