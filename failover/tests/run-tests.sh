#!/bin/bash
# Simulation tests for failover-watch.sh / failback.sh. These need no servers: ssh, systemctl and
# curl are replaced by mocks that record every call, so the safety rules can be checked:
#   - never promote while the primary is healthy
#   - never promote before FAIL_THRESHOLD consecutive failures
#   - never start the standby unless the primary was fenced first
#   - failback stops the standby BEFORE starting the primary
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/.." && pwd)"
PASS=0; FAIL=0
T=$(mktemp -d)
mk(){ cat > "$T/$1"; chmod +x "$T/$1"; }

mk ssh <<'EOF'
#!/bin/bash
echo "ssh $*" >> "$MOCK/calls"
case "$(cat "$MOCK/primary")" in
  unreachable) exit 255 ;;
  ok)   [[ "$*" == *"is-active --quiet genlayer-node && t="* ]] && exit 0 ;;
  down) [[ "$*" == *"is-active --quiet genlayer-node && t="* ]] && exit 1 ;;
esac
if [[ "$*" == *"systemctl stop genlayer-node"* ]]; then echo fenced > "$MOCK/primary_state"; exit 0; fi
if [[ "$*" == *"systemctl unmask genlayer-node"* ]]; then echo running > "$MOCK/primary_state"; exit 0; fi
exit 0
EOF
mk systemctl <<'EOF'
#!/bin/bash
echo "systemctl $*" >> "$MOCK/calls"
case "$1" in
  start) [ -f "$MOCK/standby_broken" ] && exit 1; echo active > "$MOCK/standby"; exit 0 ;;
  stop)  echo inactive > "$MOCK/standby"; exit 0 ;;
  is-active) [ "$(cat "$MOCK/standby" 2>/dev/null)" = active ] && exit 0 || exit 3 ;;
  *) exit 0 ;;
esac
EOF
mk curl <<'EOF'
#!/bin/bash
echo "curl $*" >> "$MOCK/calls"
if [[ "$*" == *"actions/poweroff"* ]]; then echo off > "$MOCK/primary_state"; exit 0; fi
if [[ "$*" == *"api.hetzner.cloud/v1/servers/"* ]]; then echo '{"server":{"status": "off"}}'; exit 0; fi
exit 0
EOF

reset(){
  export MOCK="$T/m$RANDOM"; mkdir -p "$MOCK"; echo inactive > "$MOCK/standby"; echo running > "$MOCK/primary_state"; : > "$MOCK/calls"
  export STATE_DIR="$MOCK/state" PRIMARY_HOST=root@primary SSH_KEY=/dev/null FAIL_THRESHOLD=5 \
         SSH_BIN="$T/ssh" SYSTEMCTL="$T/systemctl" CURL="$T/curl" HCLOUD_TOKEN="" HCLOUD_SERVER_ID="" NTFY_TOPIC="" \
         CLARKE_FAILOVER_CONF=/nonexistent
}
run(){ for _ in $(seq "$1"); do bash "$ROOT/failover-watch.sh" >/dev/null 2>&1; done; }
check(){ if eval "$2"; then PASS=$((PASS+1)); echo "  ok   $1"; else FAIL=$((FAIL+1)); echo "  FAIL $1"; fi; }
role(){ cat "$STATE_DIR/role" 2>/dev/null || echo standby; }
standby(){ cat "$MOCK/standby"; }

echo "1. healthy primary"
reset; echo ok > "$MOCK/primary"; run 20
check "no promotion after 20 healthy checks" '[ "$(role)" = standby ] && [ "$(standby)" = inactive ]'
check "standby never started" '! grep -q "systemctl start" "$MOCK/calls"'

echo "2. primary down, below threshold"
reset; echo down > "$MOCK/primary"; run 4
check "no promotion after 4 failures" '[ "$(role)" = standby ] && [ "$(standby)" = inactive ]'
check "primary not fenced yet" '! grep -q "systemctl stop genlayer-node" "$MOCK/calls"'

echo "3. primary down, threshold reached, SSH fence works"
reset; echo down > "$MOCK/primary"; run 5
check "promoted on 5th failure" '[ "$(role)" = active ] && [ "$(standby)" = active ]'
check "primary fenced (stopped+masked)" '[ "$(cat "$MOCK/primary_state")" = fenced ]'
check "fence happened BEFORE standby start" '[ $(grep -n "systemctl stop genlayer-node" "$MOCK/calls" | head -1 | cut -d: -f1) -lt $(grep -n "^systemctl start" "$MOCK/calls" | head -1 | cut -d: -f1) ]'

echo "4. primary unreachable, no API token (cannot fence)"
reset; echo unreachable > "$MOCK/primary"; run 10
check "NOT promoted (split-brain avoided)" '[ "$(role)" = standby ] && [ "$(standby)" = inactive ]'
check "standby never started" '! grep -q "^systemctl start" "$MOCK/calls"'
check "blocked event logged" 'grep -q "fence: FAILED" "$STATE_DIR/events.log"'

echo "5. primary unreachable, Hetzner API hard fence"
reset; echo unreachable > "$MOCK/primary"; export HCLOUD_TOKEN=test HCLOUD_SERVER_ID=123; run 5
check "promoted after confirmed power-off" '[ "$(role)" = active ] && [ "$(cat "$MOCK/primary_state")" = off ]'
check "power-off BEFORE standby start" '[ $(grep -n "actions/poweroff" "$MOCK/calls" | head -1 | cut -d: -f1) -lt $(grep -n "^systemctl start" "$MOCK/calls" | head -1 | cut -d: -f1) ]'

echo "6. flapping primary resets the counter"
reset; echo down > "$MOCK/primary"; run 4; echo ok > "$MOCK/primary"; run 1; echo down > "$MOCK/primary"; run 4
check "no promotion (never 5 in a row)" '[ "$(role)" = standby ]'
check "counter is 4 after reset" '[ "$(cat "$STATE_DIR/fails")" = 4 ]'

echo "7. standby fails to start"
reset; echo down > "$MOCK/primary"; touch "$MOCK/standby_broken"; run 5
check "role stays standby, failure logged" '[ "$(role)" = standby ] && grep -q "promotion failed" "$STATE_DIR/events.log"'

echo "8. failback order"
reset; echo down > "$MOCK/primary"; run 5; echo ok > "$MOCK/primary"; : > "$MOCK/calls"
bash "$ROOT/failback.sh" >/dev/null 2>&1
check "standby stopped before primary started" '[ $(grep -n "^systemctl stop" "$MOCK/calls" | head -1 | cut -d: -f1) -lt $(grep -n "systemctl unmask genlayer-node" "$MOCK/calls" | head -1 | cut -d: -f1) ]'
check "roles restored" '[ "$(role)" = standby ] && [ "$(standby)" = inactive ] && [ "$(cat "$MOCK/primary_state")" = running ]'

rm -rf "$T"
echo; echo "$PASS passed, $FAIL failed"; [ "$FAIL" = 0 ]
