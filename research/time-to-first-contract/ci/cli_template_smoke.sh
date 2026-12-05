#!/usr/bin/env bash
# Smoke test for `genlayer new`: a freshly scaffolded project must deploy, write and read back on a
# fee-charging network with the documented commands. Intended as a CI job in genlayer-cli, run
# against the packed CLI (npm pack) before every release.
#   CLI_TGZ=genlayer-x.y.z.tgz NETWORK=studionet bash cli_template_smoke.sh
set -euo pipefail
NETWORK=${NETWORK:-studionet}
PW=${GENLAYER_SMOKE_PASSWORD:-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')}
export npm_config_prefix=$(mktemp -d) HOME=$(mktemp -d)
export PATH="$npm_config_prefix/bin:$PATH"
npm install -g "${CLI_TGZ:-genlayer}"
cd "$(mktemp -d)"
genlayer new myProject && cd myProject
genlayer network set "$NETWORK"
genlayer account create --name smoke --password "$PW"
# `genlayer deploy` prompts for the keystore password; answer it on stdin
OUT=$(printf '%s\n' "$PW" | genlayer deploy)
echo "$OUT"
ADDR=$(echo "$OUT" | grep -oE 'Contract Address\W+0x[0-9a-fA-F]{40}' | grep -oE '0x[0-9a-fA-F]{40}')
printf '%s\n' "$PW" | genlayer write "$ADDR" create_bet --args 2024-06-20 Spain Italy '"1"'
genlayer call "$ADDR" get_bets | grep -q '2024-06-20_spain_italy'
echo "template smoke test passed: $ADDR"
