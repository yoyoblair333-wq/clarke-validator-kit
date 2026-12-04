#!/usr/bin/env bash
# Downloads promtool and blackbox_exporter into ./.tools so the pack's tests can
# run. It touches nothing outside this folder and needs no root.
set -euo pipefail
PROM_VERSION="${PROM_VERSION:-2.53.0}"
BLACKBOX_VERSION="${BLACKBOX_VERSION:-0.25.0}"
here="$(cd "$(dirname "$0")/.." && pwd)"
dest="$here/.tools"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$dest"

fetch() { # fetch <url> <member-to-keep>
  curl -fsSL --retry 3 -o "$tmp/a.tgz" "$1"
  tar -xzf "$tmp/a.tgz" -C "$tmp" --strip-components=1 --wildcards "*/$2"
  install -m 755 "$tmp/$2" "$dest/$2"
}

fetch "https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/prometheus-${PROM_VERSION}.linux-amd64.tar.gz" promtool
fetch "https://github.com/prometheus/blackbox_exporter/releases/download/v${BLACKBOX_VERSION}/blackbox_exporter-${BLACKBOX_VERSION}.linux-amd64.tar.gz" blackbox_exporter
"$dest/promtool" --version 2>&1 | head -n 1
"$dest/blackbox_exporter" --version 2>&1 | head -n 1
echo "Tools are in $dest"
