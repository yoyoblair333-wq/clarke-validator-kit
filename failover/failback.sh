#!/bin/bash
# Manual failback: hand the validator back from the standby to the repaired primary.
# Run on the STANDBY. Order matters: stop standby FIRST, confirm it is down, then unmask + start primary.
set -u
CONF="${CLARKE_FAILOVER_CONF:-/etc/clarke-failover.env}"
# shellcheck disable=SC1090
[ -f "$CONF" ] && . "$CONF"
: "${PRIMARY_HOST:?set PRIMARY_HOST}"; : "${SSH_KEY:=/root/.ssh/failover_key}"
: "${STATE_DIR:=/var/lib/clarke-failover}"; : "${STANDBY_UNIT:=genlayer-node-standby}"
: "${SSH_BIN:=ssh}" ; : "${SYSTEMCTL:=systemctl}"
rssh(){ $SSH_BIN -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=8 "$PRIMARY_HOST" "$@"; }

$SYSTEMCTL stop "$STANDBY_UNIT"; $SYSTEMCTL mask "$STANDBY_UNIT" >/dev/null 2>&1
if $SYSTEMCTL is-active --quiet "$STANDBY_UNIT"; then echo "Standby still running - aborting failback."; exit 1; fi
echo "Standby node stopped and masked."
rssh "systemctl unmask genlayer-node && systemctl start genlayer-node && sleep 15 && systemctl is-active genlayer-node" || { echo "Primary did not start - leaving standby masked; investigate primary."; exit 1; }
mkdir -p "$STATE_DIR"; echo standby > "$STATE_DIR/role"; echo 0 > "$STATE_DIR/fails"
$SYSTEMCTL unmask "$STANDBY_UNIT" >/dev/null 2>&1   # ready again, but stopped
echo "$(date -u +%FT%TZ) FAILBACK: primary active, standby back to standby" >> "$STATE_DIR/events.log"
echo "Failback complete: primary is validating, standby is armed."
