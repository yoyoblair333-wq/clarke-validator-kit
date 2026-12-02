#!/bin/bash
# Push alerts (ntfy.sh) when the node goes down, stalls (no log line for 15 min) or recovers,
# and once when validator self-stake reaches 42,000 GEN. Silent if /root/.ntfy_topic is missing.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
[ -s /root/.ntfy_topic ] || exit 0
T=$(cat /root/.ntfy_topic); V=$(cat /root/.gl-validator 2>/dev/null); H=$(hostname)
S=/root/.gl-monitor.state; touch $S
send(){ curl -s -m 15 -H "Title: $1" -H "Priority: $2" -d "$3" "https://ntfy.sh/$T" >/dev/null; }
prev=$(grep '^node=' $S | cut -d= -f2); done42=$(grep '^stake_alerted=' $S | cut -d= -f2)
if systemctl is-active --quiet genlayer-node; then n=up; else n=down; fi
last=$(journalctl -u genlayer-node -n 1 -o short-unix --no-pager | tail -n 1 | cut -d. -f1)
if [ "$n" = up ] && [ -n "$last" ] && [ $(( $(date +%s) - last )) -gt 900 ]; then n=stalled; fi
if [ "$n" != "$prev" ]; then
  if [ "$n" = up ]; then send "Clarke node UP ($H)" default "genlayer-node is running on $H"
  else send "Clarke node $n ($H)" urgent "genlayer-node is $n on $H"; fi
fi
st=""
if [ -n "$V" ] && command -v genlayer >/dev/null; then
  st=$(timeout 60 genlayer staking validator-info "$V" --network testnet-clarke 2>/dev/null | grep 'Self (vStake)' | grep -o '[0-9][0-9,.]*' | head -n 1 | tr -d , | cut -d. -f1)
fi
if [ -n "$st" ] && [ "$st" -ge 42000 ] && [ "$done42" != 1 ]; then send "Clarke stake reached ($H)" high "Self-stake is now $st GEN"; done42=1; fi
printf 'node=%s\nstake=%s\nstake_alerted=%s\nchecked=%s\n' "$n" "$st" "${done42:-0}" "$(date -u +%FT%TZ)" > $S
