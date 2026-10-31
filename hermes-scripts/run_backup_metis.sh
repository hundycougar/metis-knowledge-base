#!/usr/bin/env bash
set -euo pipefail

export PATH="/home/ubuntu/.local/bin:$PATH"
exec uv run --with boto3 python3 /home/ubuntu/.hermes/scripts/backup_metis_s3.py "$@"
