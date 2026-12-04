#!/usr/bin/env bash
# Print the GenVM source and release-artifact evidence used in findings F01-F03, F12-F14.
# Usage: scripts/genvm_checks.sh GENVM_REPO EXTRACTED_RELEASE_DIR
#   GENVM_REPO: clone of github.com/genlayerlabs/genvm (tags fetched)
#   EXTRACTED_RELEASE_DIR: genvm-linux-amd64.tar.xz of tag v0.3.0-rc7, extracted
set -euo pipefail
G=$1; R=$2; T=v0.3.0-rc7
show() { git -C "$G" show "$T:$1" | awk -v a="$2" -v b="$3" 'NR>=a && NR<=b {printf "%s:%d: %s\n", F, NR, $0}' F="$1"; }
echo "# GenVM $T = $(git -C "$G" rev-list -n1 $T)"
echo "## Default LLM config in source: backends and the env var each one reads"
show modules/install/config/genvm-module-llm.yaml 21 93 | grep -E "^\S+:[0-9]+:   [a-z]+:$|enabled|ENV\["
echo "## Release build deletes the dev backend"
show support/scripts/patch-llm-config.py 22 22
echo "## Shipped config in the release artifact"
grep -nE "^  [a-z]+:$|enabled|ENV\[" "$R/config/genvm-module-llm.yaml" | sed "s|^|release:config/genvm-module-llm.yaml:|"
ls "$R/config" | sed 's/^/release:config\//'
echo "## An unset \${ENV[X]} becomes an empty string"
show executor/crates/common/src/templater.rs 62 76
echo "## Backend key handling (key required; empty key -> warn + disabled; none left -> error)"
show modules/implementation/src/llm/config.rs 62 72
show modules/implementation/src/llm/mod.rs 110 133
strings "$R/bin/genvm-modules" | grep -oE "could not detect key for backend|no valid backend detected" | sort -u | sed 's/^/release:bin\/genvm-modules string: /'
echo "## Ollama endpoints (text vs JSON)"
show modules/implementation/src/llm/providers.rs 519 519
show modules/implementation/src/llm/providers.rs 578 578
strings "$R/bin/genvm-modules" | grep -oE "/api/ ?generate" | sort -u | sed 's/^/release:bin\/genvm-modules string: /'
echo "## Manager module routes"
show modules/implementation/src/manager/mod.rs 149 172 | grep 'path!'
show modules/implementation/src/manager/modules.rs 173 210 | grep -E "restart|from_reader"
echo "## Default Lua: per-token charge"
sed -n '10,20p' "$R/config/genvm-llm-default.lua" | sed 's/^/release:config\/genvm-llm-default.lua: /'
