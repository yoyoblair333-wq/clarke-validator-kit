#!/usr/bin/env bash
# Patch arm for genlayer-js: apply patches/0005 (exports map with types/require conditions) to the published
# 2.2.0 tarball's package.json, repack, and run attw. Usage: scripts/measure_js_patch.sh <scratch dir>
set -eu
S=$(cd "$1" && pwd); HERE=$(cd "$(dirname "$0")/.." && pwd)
rm -rf "$S/repack" && mkdir -p "$S/repack" && tar -xzf "$S/npm/genlayer-js-2.2.0.tgz" -C "$S/repack"
python3 -I - "$S/repack/package/package.json" "$HERE/patches/0005-genlayer-js-exports-types.patch" <<'PY'
import json, sys
pkg, patch = sys.argv[1], open(sys.argv[2]).read()
# post-image of the hunk: context (' ') and added ('+') lines; keep the typesVersions + exports keys
body = "\n".join(l[1:] for l in patch.split("\n@@", 1)[1].split("\n")[1:] if l[:1] in "+ ")
s, e = body.index('"typesVersions"'), body.index('"keywords"')
d = json.load(open(pkg)); d.update(json.loads("{" + body[s:e].strip().rstrip(",") + "}"))
json.dump(d, open(pkg, "w"), indent=2)
PY
(cd "$S/repack" && tar -czf genlayer-js-2.2.0+0005.tgz package)
(cd "$S/tools" && npx attw "$S/repack/genlayer-js-2.2.0+0005.tgz" --format json > "$HERE/data/raw/ts/attw-2.2.0+0005.json" 2>/dev/null || true)
