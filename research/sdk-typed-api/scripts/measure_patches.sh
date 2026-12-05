#!/usr/bin/env bash
# Patch arm: M1 + M3 on the rebuilt/patched packages. Usage: scripts/measure_patches.sh <scratch dir>
# Expects venvs: vp19 (wheel built from v0.19.2 + patches/0001), vpgltest (gltest 0.30.2 + 0002),
# vpatched (main 38dc2be + 0003). Raw outputs go to data/raw/patched/.
set -u
S=$(cd "$1" && pwd); HERE=$(cd "$(dirname "$0")/.." && pwd); R=$HERE/data/raw/patched; mkdir -p "$R"
for w in "$S"/built/*.whl; do echo "== $(basename "$w") $(sha256sum "$w" | cut -c1-64)"; unzip -l "$w" | awk '{print $4}' | grep -E '(^|/)py\.typed$' || echo "(no py.typed)"; done > "$R/built_wheels.txt"
vt(){ ( cd "$S" && VIRTUAL_ENV="$S/$2" PATH="$S/$2/bin:$PATH" pyright --verifytypes "$3" --ignoreexternal --outputjson > "$R/verifytypes-$1.json" 2>/dev/null ); }
vt genlayer_py-0.19.2+0001 vp19 genlayer_py
vt gltest-0.30.2+0002 vpgltest gltest
vt genlayer_py-main-38dc2be+0003 vpatched genlayer_py
# latent-v19 (created by measure_py.sh) = 0.19.2 with only an empty py.typed added, no re-export fix
for v in latent-v19 vp19 vpatched; do for f in client_ok client_bugs; do
  ( cd "$HERE/corpus/py" && mypy --strict --no-incremental --cache-dir=/dev/null --python-executable "$S/$v/bin/python" --show-error-codes --no-color-output --any-exprs-report "$R/anyexprs-$v-$f" $f.py > "$R/mypy-$v-$f.txt" 2>&1; echo "exit=$?" >> "$R/mypy-$v-$f.txt" )
  ( cd "$HERE/corpus/py" && VIRTUAL_ENV="$S/$v" PATH="$S/$v/bin:$PATH" pyright --outputjson -p "$HERE/scripts/pyrightconfig.strict.json" $f.py > "$R/pyright-$v-$f.json" 2>/dev/null )
done; done
