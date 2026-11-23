# Remove Discord

James, 2026-11-23. One removal. No migration. `DISCORD_*` env vars and the three lines in `app/compose.yaml` stay until he says otherwise. Cron already delivers to the local job log (`1d7d086`).

## Decisions

1. Meeting prep is dropped. The Daily tab's meeting list is enough. The capture worker no longer runs that sweep, and it no longer gates the sweep on `DISCORD_BOT_TOKEN`.
2. WORK nudges keep a content-free ntfy push. Their full text is not posted and not printed. Personal nudges keep the ntfy payload they already had. `nudges deliver` still respects the budget and the 07:30 / 13:00 / 18:30 slots, and prints only a count.
3. Discord `#capture` is dropped. Email, HTTP, dashboard, and MCP capture stay. The `discord` channel string and old provenance keys stay so existing rows remain valid.
4. A finished agent job is announced with ntfy. A WORK-scoped job stays content-free. Otherwise the push title is "Metis job finished" plus the job title.

Also removed: the Discord bot, both `start-discord-bot.sh` scripts, both `discord_post.sh` scripts, the Discord copy of the morning digest, and `GET /capture/nudge/{id}`. Email digest and the signed `POST /capture/nudge/{id}/{action}` stay. `nudges.phone` stays. The grooming tag `discord` stays. The morning-digest throttled wrapper is still live and may set `service.discord`; that attribute is ignored and the email still sends once per day.
