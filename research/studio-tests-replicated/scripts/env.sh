# Shared paths. Override any of them in the environment.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
W="${W71:-/tmp/w71}"
STUDIO="${STUDIO:-$W/genlayer-studio}"     # genlayer-studio v0.123.6 (41c7366), shallow clone. The folder name must not be a Python identifier (amendment A1)
VUNIT="${VUNIT:-$W/venv-unit}"             # python 3.12 + backend/requirements.txt + pytest-cov pytest-xdist
VINTEG="${VINTEG:-$W/venv-integ}"          # python 3.12 + requirements.txt + requirements.test.txt + backend/requirements.txt
NODEBIN="${NODEBIN:-$W/node24/node_modules/node-linux-x64/bin}"
PGBIN="${PGBIN:-/usr/lib/postgresql/16/bin}"
PGDATA_DIR="${PGDATA_DIR:-$W/pgdata}"
PGPORT="${PGPORT:-55432}"
DATA="$HERE/data"
export PYTHONHASHSEED=0   # fixed seed for every Python run (NC2)
