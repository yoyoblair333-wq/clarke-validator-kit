#!/usr/bin/env bash
# Reproduce every number in README.md.
# Needs: python3, pip install lupa pyyaml; and for the contract profile, a venv with
#   genlayer-test==0.29.2 plus clones of the five contract repos next to each other in $REPOS.
set -euo pipefail
cd "$(dirname "$0")"
python3 bench_greybox.py
python3 bench_accuracy.py
if [ -n "${REPOS:-}" ]; then
  mkdir -p results/raw
  for r in recallwatch termswatch priceguard claimcheck propcourt; do
    (cd "$REPOS/$r" && BENCH_OUT="$OLDPWD/results/raw/$r.json" PYTHONPATH="$OLDPWD" python -m pytest -p bench_plugin -q)
  done
  python3 summarize_contracts.py
fi
