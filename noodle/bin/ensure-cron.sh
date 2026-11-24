#!/usr/bin/env bash
# After a box replacement, the cron package, /etc/apt/apt.conf.d/99no-srv, and
# the user crontab in /var/spool are gone. Reinstall cron if needed, reload
# /home/box/metis/crontab.box when the user has no crontab, and start the
# daemon. Idempotent; silent when healthy unless ENSURE_CRON_VERBOSE=1.
#
# Env (optional, for tests):
#   ENSURE_CRON_LOG, ENSURE_CRON_DRY_RUN, ENSURE_CRON_VERBOSE, ENSURE_CRON_LOCK
#   ENSURE_CRON_CRONTAB_FILE   persisted crontab (default /home/box/metis/crontab.box)
#   ENSURE_CRON_APT_NOSRV      apt config path
#   ENSURE_CRON_BIN / ENSURE_CRON_CRONTAB  binaries to check
set -uo pipefail

export PATH="${PATH:-/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin}"
LOG="${ENSURE_CRON_LOG:-/home/box/metis/logs/ensure-cron.log}"
DRY="${ENSURE_CRON_DRY_RUN:-0}"
VERBOSE="${ENSURE_CRON_VERBOSE:-0}"
LOCK="${ENSURE_CRON_LOCK:-/tmp/metis-ensure-cron.lock}"
CRONTAB_FILE="${ENSURE_CRON_CRONTAB_FILE:-/home/box/metis/crontab.box}"
APT_NOSRV="${ENSURE_CRON_APT_NOSRV:-/etc/apt/apt.conf.d/99no-srv}"
CRON_BIN="${ENSURE_CRON_BIN:-/usr/sbin/cron}"
CRONTAB_BIN="${ENSURE_CRON_CRONTAB:-/usr/bin/crontab}"
APT_NOSRV_BODY='Acquire::EnableSrvRecords "false";'

mkdir -p "$(dirname "$LOG")"
log() { echo "$(date -Is) $*" >>"$LOG"; }

exec 9>"$LOCK"
if ! flock -w 120 9; then
  log "FAIL could not acquire lock $LOCK"
  exit 1
fi

run() {
  if [ "$DRY" = 1 ]; then
    log "dry-run, would: $*"
    return 0
  fi
  "$@"
}

rc=0

if [ ! -f "$APT_NOSRV" ]; then
  log "apt no-SRV config missing; writing $APT_NOSRV"
  if [ "$DRY" = 1 ]; then
    log "dry-run, would: write Acquire::EnableSrvRecords false to $APT_NOSRV"
  else
    if printf '%s\n' "$APT_NOSRV_BODY" | sudo -n tee "$APT_NOSRV" >/dev/null && sudo -n chmod 644 "$APT_NOSRV"; then
      log "wrote $APT_NOSRV"
    else
      log "FAIL could not write $APT_NOSRV"
      rc=1
    fi
  fi
fi

if [ ! -x "$CRON_BIN" ] || [ ! -x "$CRONTAB_BIN" ]; then
  log "cron package missing; installing cron"
  if [ "$DRY" = 1 ]; then
    log "dry-run, would: sudo -n apt-get update && sudo -n apt-get install -y --no-install-recommends cron"
    rc=1
  else
    if sudo -n apt-get update >>"$LOG" 2>&1 && sudo -n apt-get install -y --no-install-recommends cron >>"$LOG" 2>&1; then
      log "installed cron"
    else
      log "FAIL apt-get install cron"
      rc=1
    fi
  fi
fi

if [ -x "$CRONTAB_BIN" ]; then
  if "$CRONTAB_BIN" -l >/dev/null 2>&1; then
    [ "$VERBOSE" = 1 ] && log "crontab: already loaded"
  else
    if [ ! -s "$CRONTAB_FILE" ]; then
      log "FAIL no user crontab and persisted file missing or empty: $CRONTAB_FILE"
      rc=1
    else
      log "no user crontab; loading $CRONTAB_FILE"
      if [ "$DRY" = 1 ]; then
        log "dry-run, would: crontab $CRONTAB_FILE"
        rc=1
      elif "$CRONTAB_BIN" "$CRONTAB_FILE"; then
        log "loaded crontab from $CRONTAB_FILE"
      else
        log "FAIL crontab $CRONTAB_FILE"
        rc=1
      fi
    fi
  fi
fi

if pgrep -x cron >/dev/null 2>&1; then
  [ "$VERBOSE" = 1 ] && log "cron: running"
else
  log "cron daemon not running; starting"
  if [ "$DRY" = 1 ]; then
    log "dry-run, would: start $CRON_BIN"
    rc=1
  else
    started=0
    if [ -x /etc/init.d/cron ]; then
      if sudo -n /etc/init.d/cron start >>"$LOG" 2>&1; then
        started=1
      fi
    fi
    if [ "$started" != 1 ]; then
      if sudo -n "$CRON_BIN"; then
        started=1
      fi
    fi
    if [ "$started" = 1 ] && pgrep -x cron >/dev/null 2>&1; then
      log "cron daemon started"
    else
      log "FAIL could not start cron"
      rc=1
    fi
  fi
fi

exit "$rc"
