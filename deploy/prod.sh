#!/bin/bash
# Production compose wrapper (project personal-assistant-design) on the box.
cd /home/box/metis/personal-assistant-design || exit 1
exec sg docker -c "docker compose --env-file .env.production -f compose.yaml -f infra/docker/compose.production.yaml $(printf '%q ' "$@")"
