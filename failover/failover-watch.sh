#!/bin/bash
# Clarke validator failover: active/standby with fencing.
#
# Runs on the STANDBY server (cron, every minute). The standby holds an encrypted copy of
# the primary's operator keystore and a ready-but-stopped node (genlayer-node-standby.service).
# It promotes itself ONLY when:
#   1. the primary has failed FAIL_THRESHOLD consecutive health checks, AND
#   2. the primary has been FENCED: its node confirmed stopped over SSH, or the whole server
#      powered off through the Hetzner Cloud API.
# Never run two nodes with the same operator key. Fencing first is what prevents that.
#
# Config: /etc/clarke-failover.env (see failover.env.example)
set -u
CONF="${CLARKE_FAILOVER_CONF:-/etc/clarke-failover.env}"
# shellcheck disable=SC1090
[ -f "$CONF" ] && . "$CONF"
: "${PRIMARY_HOST:?set PRIMARY_HOST}"            # e.g. root@5.222.3.54
: "${SSH_KEY:=/root/.ssh/failover_key}"
: "${FAIL_THRESHOLD:=5}"                         # consecutive failed checks before failover (1/min)
: "${STALL_SECONDS:=600}"                        # primary log silence that counts as a failure
: "${STATE_DIR:=/var/lib/clarke-failover}"
: "${STANDBY_UNIT:=genlayer-node-standby}"
: "${HCLOUD_TOKEN:=}"                            # optional: Hetzner API token for hard fencing
: "${HCLOUD_SERVER_ID:=}"                        # optional: primary's Hetzner server id
: "${NTFY_TOPIC:=}"
: "${SSH_BIN:=ssh}" ; : "${SYSTEMCTL:=systemctl}" ; : "${CURL:=curl}"

mkdir -p "$STATE_DIR"
FAILS_FILE="$STATE_DIR/fails"; ROLE_FILE="$STATE_DIR/role"; LOG="$STATE_DIR/events.log"
role=$(cat "$ROLE_FILE" 2>/dev/null || echo standby)
fails=$(cat "$FAILS_FILE" 2>/dev/null || echo 0)

log(){ echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
notify(){ [ -n "$NTFY_TOPIC" ] && $CURL -s -m 10 -H "Title: $1" -H "Priority: ${3:-high}" -d "$2" "https://ntfy.sh/$NTFY_TOPIC" >/dev/null; return 0; }
rssh(){ $SSH_BIN -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=8 -o StrictHostKeyChecking=accept-new "$PRIMARY_HOST" "$@"; }

# Healthy = node service active AND it logged something in the last STALL_SECONDS.
primary_healthy(){
  rssh "systemctl is-active --quiet genlayer-node && t=\$(journalctl -u genlayer-node -n1 -o short-unix --no-pager | tail -n1 | cut -d. -f1) && [ -n \"\$t\" ] && [ \$(( \$(date +%s) - t )) -lt $STALL_SECONDS ]" 2>/dev/null
}

# Fence = make sure the primary node CANNOT be running. Returns 0 only when that is certain.
fence_primary(){
  if rssh "systemctl stop genlayer-node; systemctl mask genlayer-node; ! systemctl is-active --quiet genlayer-node" 2>/dev/null; then
    log "fence: primary node stopped+masked over SSH"; return 0
  fi
  if [ -n "$HCLOUD_TOKEN" ] && [ -n "$HCLOUD_SERVER_ID" ]; then
    if $CURL -sf -m 20 -X POST -H "Authorization: Bearer $HCLOUD_TOKEN" "https://api.hetzner.cloud/v1/servers/$HCLOUD_SERVER_ID/actions/poweroff" >/dev/null; then
      sleep 20
      st=$($CURL -sf -m 20 -H "Authorization: Bearer $HCLOUD_TOKEN" "https://api.hetzner.cloud/v1/servers/$HCLOUD_SERVER_ID" | grep -o '"status": *"[a-z]*"' | head -n1 | grep -o '[a-z]*"$' | tr -d '"')
      if [ "$st" = "off" ]; then log "fence: primary powered off via Hetzner API"; return 0; fi
      log "fence: Hetzner poweroff sent but status=$st"
    fi
  fi
  log "fence: FAILED (SSH unreachable and no confirmed power-off)"; return 1
}

if [ "$role" = "active" ]; then
  # Already promoted: just make sure the standby node stays up.
  $SYSTEMCTL is-active --quiet "$STANDBY_UNIT" || { $SYSTEMCTL start "$STANDBY_UNIT"; log "active: restarted $STANDBY_UNIT"; }
  exit 0
fi

if primary_healthy; then
  [ "$fails" != 0 ] && log "primary healthy again after $fails failed check(s)"
  echo 0 > "$FAILS_FILE"; exit 0
fi

fails=$((fails + 1)); echo "$fails" > "$FAILS_FILE"
log "primary check failed ($fails/$FAIL_THRESHOLD)"
[ "$fails" -lt "$FAIL_THRESHOLD" ] && exit 0

if ! fence_primary; then
  notify "Clarke failover BLOCKED" "Primary unhealthy for $fails checks but could not be fenced. Standby NOT started (avoids double-signing). Check the primary now." urgent
  exit 1
fi

$SYSTEMCTL unmask "$STANDBY_UNIT" >/dev/null 2>&1
if $SYSTEMCTL start "$STANDBY_UNIT" && $SYSTEMCTL is-active --quiet "$STANDBY_UNIT"; then
  echo active > "$ROLE_FILE"; echo 0 > "$FAILS_FILE"
  log "PROMOTED: standby node is now validating"
  notify "Clarke failover: standby PROMOTED" "Primary fenced after $fails failed checks; standby node is now running the validator." urgent
else
  log "promotion failed: $STANDBY_UNIT did not start"
  notify "Clarke failover FAILED" "Primary fenced but standby node did not start. Validator is DOWN. Act now." urgent
  exit 1
fi
