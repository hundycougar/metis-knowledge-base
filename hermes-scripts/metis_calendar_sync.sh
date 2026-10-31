#!/usr/bin/env bash
# Cron runs .py scripts with Hermes's bundled Python, which lacks websockets (needed by
# mac_calendar.py), so run metis_calendar_sync.py with the Hermes venv instead.
exec /home/ubuntu/.hermes/hermes-agent/venv/bin/python3 /home/ubuntu/.hermes/scripts/metis_calendar_sync.py "$@"
