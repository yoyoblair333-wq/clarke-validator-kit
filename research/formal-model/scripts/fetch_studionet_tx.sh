#!/bin/bash
# Read-only fetch of one studionet transaction by hash with curl; keeps it if it has a consensus history.
h="$1"; out="$2/$h.json"
[ -s "$out" ] && exit 0
curl -s -m 60 -X POST https://studio.genlayer.com/api -H 'content-type: application/json' \
  --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"eth_getTransactionByHash\",\"params\":[\"$h\"]}" -o "$out.tmp"
if grep -q '"consensus_history"' "$out.tmp" 2>/dev/null; then mv "$out.tmp" "$out"; else rm -f "$out.tmp"; fi
