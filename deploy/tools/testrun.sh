#!/bin/sh
# Run staged code against the SCRATCH database assistant_groomtest (never prod). Usage: testrun.sh <cmd...>
set -e
S=/home/box/metis/grooming-20261030/stage
URL=$(docker exec personal-assistant-design-api-1 printenv DATABASE_URL)
TURL="${URL%/*}/assistant_groomtest"
case "$TURL" in */assistant_groomtest) ;; *) echo "bad url"; exit 2;; esac
exec docker run --rm -i --network personal-assistant-design_internal -e DATABASE_URL="$TURL" \
  -v $S/src:/app/src:ro -v $S/migrations:/app/migrations:ro -v /home/box/metis/grooming-20261030/out:/out \
  -w /app personal-assistant-design-python:latest "$@"
