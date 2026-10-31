# Desktop last-resort model (cachmeifyoucan)

Hermes's final `fallback_providers` entry: tried only after OpenRouter qwen and Gemini
flash-lite both fail (rate limit, credits, daily cap, outage). If the desktop
is off, that step fails like any other provider; nothing on the VPS depends on it.

- Host: `cachmeifyoucan` (RTX 4070 12 GB). Copy of `~/metis-ollama/compose.yaml`.
- Model: `qwen3.5:9b` (262k native context, tools). Hermes Agent refuses models serving < 64k,
  which rules out `qwen3:8b` (40,960 max). At 64k with flash attention and a q8 KV cache it uses
  ~6.8 GB, 100% GPU; unloads after 5 minutes idle.
- Exposure: container publishes `127.0.0.1:11435` only; tailnet access via
  `tailscale serve --bg --tcp 11435 tcp://127.0.0.1:11435` (operator set, persists). Never LAN.
- Hermes (`~/.hermes/config.yaml` on the VPS): provider `metis-local`
  (`api: http://100.111.19.84:11435/v1`, `key_env: METIS_LOCAL_LLM_KEY` placeholder; Ollama has
  no auth) and fallback entry `{provider: metis-local, model: qwen3.5:9b}`.
- Up: `cd ~/metis-ollama && docker compose up -d && docker exec metis-ollama ollama pull qwen3.5:9b`
