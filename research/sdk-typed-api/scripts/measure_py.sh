#!/usr/bin/env bash
# NOTE: pyright ignores --pythonpath here (it resolved the system site-packages on the first run),
# so each pyright call runs with the subject venv activated (VIRTUAL_ENV + PATH).
# M1-M3 for the Python subjects. Usage: scripts/measure_py.sh <scratch dir with venvs and wheels>
# Raw outputs go to data/raw/. Needs pyright 1.1.414 and mypy 2.3.1 on PATH.
set -u
S=$(cd "$1" && pwd); HERE=$(cd "$(dirname "$0")/.." && pwd); R=$HERE/data/raw; mkdir -p "$R"/{verifytypes,mypy,pyright,pytyped}
{ pyright --version; mypy --version; python3 --version; node --version; } > "$R/tool_versions.txt" 2>&1
# M2: py.typed presence in the shipped wheels
for w in "$S"/wheels/*.whl; do echo "== $(basename "$w") $(sha256sum "$w" | cut -c1-64)"; unzip -l "$w" | awk '{print $4}' | grep -E '(^|/)py\.typed$' || echo "(no py.typed)"; done > "$R/pytyped/wheels.txt"
vt(){ # name venv package
  ( cd "$S" && VIRTUAL_ENV="$S/$2" PATH="$S/$2/bin:$PATH" pyright --verifytypes "$3" --ignoreexternal --outputjson > "$R/verifytypes/$1.json" 2> "$R/verifytypes/$1.stderr"; echo "exit=$?" >> "$R/verifytypes/$1.stderr" ); }
vt genlayer_py-0.19.2 v19 genlayer_py
vt genlayer_py-0.20.0rc1 v20 genlayer_py
vt genlayer_py-main-38dc2be vmain genlayer_py
vt gltest-0.30.2 vgltest gltest
vt attrs-25.4.0 vattrs attrs
# latent scores: same package with an empty py.typed added (copy of the venv)
for pair in "genlayer_py-0.19.2:v19:genlayer_py" "gltest-0.30.2:vgltest:gltest"; do
  IFS=: read n v p <<< "$pair"; rm -rf "$S/latent-$v"; cp -a "$S/$v" "$S/latent-$v"
  sp=$(ls -d "$S"/latent-$v/lib/python3.13/site-packages); touch "$sp/$p/py.typed"; vt "$n+py.typed" "latent-$v" "$p"
done
# NC2: rc1 copy with py.typed deleted
rm -rf "$S/nc2-v20"; cp -a "$S/v20" "$S/nc2-v20"; rm -f "$S"/nc2-v20/lib/python3.13/site-packages/genlayer_py/py.typed
vt NC2-genlayer_py-0.20.0rc1-minus-py.typed nc2-v20 genlayer_py
# M3: corpora under mypy --strict and pyright strict
for v in v19 v20 vmain nc2-v20 vempty; do
  for f in client_ok client_bugs; do
    ( cd "$HERE/corpus/py" && mypy --strict --no-incremental --cache-dir=/dev/null --python-executable "$S/$v/bin/python" --show-error-codes --no-color-output --any-exprs-report "$R/mypy/anyexprs-$v-$f" $f.py > "$R/mypy/$v-$f.txt" 2>&1; echo "exit=$?" >> "$R/mypy/$v-$f.txt" )
    ( cd "$HERE/corpus/py" && VIRTUAL_ENV="$S/$v" PATH="$S/$v/bin:$PATH" pyright --outputjson -p "$HERE/scripts/pyrightconfig.strict.json" $f.py > "$R/pyright/$v-$f.json" 2>/dev/null )
  done
done
