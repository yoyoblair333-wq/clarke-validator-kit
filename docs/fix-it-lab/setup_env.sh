#!/usr/bin/env bash
# Set up the toolchain the fix-it lab runs on, then print the command that verifies the lab.
#
#   bash setup_env.sh
#
# Creates a virtual environment with genlayer-test 0.29.2 (default ~/.cache/fix-it-lab/venv,
# override with FIL_VENV) and makes sure the GenVM v0.2.16 release, which holds the runner the
# contracts pin (py-genlayer:1jb45aa8...), is in ~/.cache/gltest-direct/. The release is
# downloaded once (about 217 MB) from the genvm GitHub releases and checked against its sha256.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${FIL_VENV:-$HOME/.cache/fix-it-lab/venv}"
CACHE="$HOME/.cache/gltest-direct"
TARBALL="$CACHE/genvm-universal-v0.2.16.tar.xz"
TARBALL_SHA256="4f0b358ec98ec148be9b95cdfb0f0e1a6cbe64da0194fdfac3fffc6f5d1d93e2"

if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q "genlayer-test==0.29.2" pytest
"$VENV/bin/python" -c "import gltest.direct, pytest, genlayer_py" \
  || { echo "genlayer-test did not import in $VENV" >&2; exit 1; }

mkdir -p "$CACHE"
if [ ! -f "$TARBALL" ]; then
  curl -fL --retry 3 -o "$TARBALL.part" \
    "https://github.com/genlayerlabs/genvm/releases/download/v0.2.16/genvm-universal.tar.xz"
  mv "$TARBALL.part" "$TARBALL"
fi
echo "$TARBALL_SHA256  $TARBALL" | sha256sum -c --quiet \
  || { echo "unexpected sha256 for $TARBALL" >&2; exit 1; }

echo "Toolchain ready: $VENV/bin/python"
echo "Grade the lab:   $VENV/bin/python $HERE/grade.py"
echo "Verify the lab:  cd $HERE && FIL_PY=$VENV/bin/python python3 -I verify.py"
