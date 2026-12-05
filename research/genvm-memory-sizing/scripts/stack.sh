#!/usr/bin/env bash
# Start (up) or stop (down) the local stack for one GenVM release.
# usage: stack.sh up|down <release_dir> <work_dir>
set -eu
cmd=$1; REL=$2; W=$3
HERE="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$W"
if [ "$cmd" = up ]; then
	python3 -I "$HERE/scripts/fixtures.py" page 192.88.99.78 8078 "$HERE/pages" > "$W/page.log" 2>&1 & echo $! > "$W/page.pid"
	python3 -I "$HERE/scripts/fixtures.py" llm 3979 > "$W/llmstub.log" 2>&1 & echo $! > "$W/llmstub.pid"
	( cd "$WEBDRIVER" && exec env -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY -u all_proxy -u ALL_PROXY PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium node dist/index.js --port 4478 ) > "$W/wd.log" 2>&1 & echo $! > "$W/wd.pid"
	python3 -I "$HERE/scripts/make_llm_config.py" "$REL" "$W/genvm-module-llm.yaml"
	sleep 3
else
	for p in wd llmstub page; do
		[ -f "$W/$p.pid" ] && kill "$(cat "$W/$p.pid")" 2>/dev/null || true
		rm -f "$W/$p.pid"
	done
fi
