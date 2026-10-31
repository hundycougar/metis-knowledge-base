# Hermes Plugins

Third-party Hermes plugins the owner installed on the VPS (`~/.hermes/plugins/`), how each one fits daily use and operations, and the rules that keep them consistent with the architecture. Enabled state lives in `plugins.enabled` in `~/.hermes/config.yaml`. Our own plugins (`personal-assistant`, `projects`, `hostinclusion`, `ponytail`) are documented elsewhere; the `daily-view` plugin was retired on 2026-10-07 (its Daily View is now the Daily tab of `personal-assistant`, ADR-013).

Reviewed 2026-10-02.

## Rules

1. **Metis is the one knowledge base (ADR-011).** A plugin may keep its own cache or working store. Anything worth keeping — a fact, task, article or artifact — goes into Metis through MCP or capture, never only into a plugin store.
2. **Tool count costs money.** Every enabled tool's schema is sent with each Hermes call, and on cheap models extra tools also lower quality. Only enable plugins whose tools Hermes actually uses on the VPS. UI-only plugins cost no tokens.
3. **No background agent spend without a cap.** Plugins that run agents or AI summaries on their own must have a cost guard before they are enabled (budget: $30–60/mo).
4. **Screen-bound plugins don't run on the VPS.** It is headless (no `DISPLAY`) and has no desktop apps. Run them on a desktop Hermes if wanted.

## Enabled

| Plugin | Adds | Daily use | Operations |
|---|---|---|---|
| `weather` 2.1.0 | 13 `wx_*` tools (NWS conditions, forecast, alerts, radar/model images, calculations) | Weather for the morning review and the Daily View; `wx_alerts` for severe weather. | 13 tool schemas on every call. If only the brief needs weather, consider limiting it to that job's toolset. |
| `hermes-lcm-x` 0.24.3 | Context engine: 15 `lcm_*` tools, 4 hooks (`pre_llm_call`, `post_llm_call`, `subagent_start`, `subagent_stop`) | Hermes keeps full conversation history instead of lossy compaction, so long chats forget less. | Stores raw messages in `~/.hermes/lcm.db` (SQLite). This is chat memory, **not** a knowledge base: durable facts still go to Metis (rule 1). TODO: the repo backup (`infra/docker/backup-postgres.sh`) covers PostgreSQL only; confirm whatever backs up `~/.hermes/state.db` also covers `lcm.db` (stop writers or use the SQLite backup API; see the plugin README). It holds whatever was said in chat, including anything sensitive — treat it like `state.db`. Its hooks run on every LLM call; if Hermes misbehaves, check `lcm_doctor` first. |
| `home-dashboard` 1.3.0 | Hermes Web/Desktop home page with draggable widgets | Landing page in the Hermes dashboard. | UI only, no tokens. Layout persists in `~/.hermes/plugins/home-dashboard/layout.json`; the folder must keep that name. |
| `provider-usage` 0.2.0 | Per-provider quota/balance in the status bar | Glance at spend and remaining credit. | UI only. Main tool for watching the monthly budget; pair with the `ai_eval report` cost log. |

## Disabled (2026-10-02)

| Plugin | Adds | Why disabled | To re-enable |
|---|---|---|---|
| `hermes-windows-computer-use` | 37 `computer_use_*` tools (screen capture, mouse/keyboard) | No screen on the VPS (rule 4); 37 tool schemas per call (rule 2); large security surface. | Desktop Hermes only, never the VPS. |
| `td` (TouchDesigner) | MCP server + skill | Needs TouchDesigner running on the same machine (rule 4). | Desktop Hermes only. |
| `deskrpg` 0.16.0 | `artifact_save`, `propose_kanban_card`, 2 hooks, own kanban and artifact store | Second task store and second artifact store (rule 1). It is a game layer ("Hermes Town"). | Game/visualisation only; Hermes must not file real tasks or artifacts there. Its two hooks run on every call. |
| `hermes-workflows` 1.1.3 | `workflow` tool: agent-owned DAGs with a background runner | The runner spawns agent nodes on its own (rule 3). | Add a per-workflow cost cap first. Development workflows go to Claude Code, not Hermes models. |
| `rss-reader` 1.1.0 | `rss` tool, reader page, AI summaries | AI summaries cost tokens (rule 3); saved articles stay in the reader's store (rule 1). Overlaps `hermes-newswire`. | Use one of the two news plugins, not both. Articles worth keeping go to Metis via capture (link enrichment keeps full text and provenance). Turn off AI summaries or route them to a cheap model. |
| `hermes-newswire` 0.1.0 | Desktop news ticker (RSS/Atom/JSON Feed) | Overlaps `rss-reader`; Desktop only. | Fine to re-enable: no API keys or tokens for routine use. Same capture rule as `rss-reader`. |
