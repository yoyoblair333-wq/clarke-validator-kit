#!/usr/bin/env bash
# Replicate the genlayer-py test suites as documented, then against hosted studionet.
# Usage: scripts/run_all.sh [workdir]   (needs git, uv, Python 3.12; no keys: studionet tests use fresh in-memory accounts)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-/tmp/replicate-genlayer-py}"
COMMIT=38dc2bec7d739f546f25a9b9d31959dc5c61b435
mkdir -p "$WORK/logs"
cd "$WORK"
[ -d genlayer-py ] || git clone https://github.com/genlayerlabs/genlayer-py.git
cd genlayer-py && git checkout -q "$COMMIT" && uv sync --group dev

run() {  # run <logname> <env...> -- <pytest args...>
  local log="$WORK/logs/$1.log"; shift
  local s; s=$(date +%s)
  env "$@" > "$log" 2>&1
  echo "exit=$? wall=$(( $(date +%s) - s ))s" >> "$log"
  grep -E "^=+ .*(passed|failed|error).* =+$" "$log" | tail -1
}

# 1. Unit suite, exactly as the Tests workflow runs it (offline)
run 01-unit             PATH="$PATH" uv run pytest tests/unit --disable-warnings -m "not testnet" -q -p no:cacheprovider
# 2. Smoke suite, as documented (read-only calls to rpc.testnet-chain.genlayer.com)
run 02-smoke            PATH="$PATH" uv run pytest tests/unit/smoke -v -m testnet -p no:cacheprovider -rfEs
# 3. Contract e2e against hosted studionet, as documented (-m studionet), no changes
run 03-e2e-studionet    PATH="$PATH" uv run pytest tests/e2e -m studionet -v -p no:cacheprovider -rfEs --durations=0
# 4. Same, with fees injected when the test omits them
run 04-e2e-fees-only    PATH="$PATH" PYTHONPATH="$HERE" COMPAT_FEES=1 COMPAT_RUNNER=0 \
    uv run pytest tests/e2e -m studionet -v -s -p studio_compat -p no:cacheprovider -rfEs --durations=0
# 5. Fees + runner tag :test -> :latest
run 05-e2e-fees-runner  PATH="$PATH" PYTHONPATH="$HERE" COMPAT_FEES=1 COMPAT_RUNNER=1 \
    uv run pytest tests/e2e -m studionet -v -s -p studio_compat -p no:cacheprovider -rfEs --durations=0
# 6. Which header/API form studionet accepts (Storage contract, 5 variants)
uv run python -I "$HERE/probe_runner_api.py" | tee "$WORK/logs/06-probe-runner-api.log"
# 7. Fees + pinned runner + mechanical migration to the current contract API
run 07-e2e-fees-pin-migrated PATH="$PATH" PYTHONPATH="$HERE" COMPAT_FEES=1 COMPAT_RUNNER=pin \
    uv run pytest tests/e2e -m studionet -v -s -p studio_compat -p no:cacheprovider -rfEs --durations=0 --tb=line
# 8. The two message-emitting tests, with Studio's per-call quote for writes (sizes messageAllocations)
run 13-multi-tenant-write-estimate PATH="$PATH" PYTHONPATH="$HERE" COMPAT_FEES=1 COMPAT_RUNNER=pin COMPAT_WRITE_ESTIMATE=1 \
    uv run pytest tests/e2e/tests/test_multi_tenant_storage.py -m studionet -q -s -p studio_compat -p no:cacheprovider --tb=short
run 14-oracle-factory-write-estimate PATH="$PATH" PYTHONPATH="$HERE" COMPAT_FEES=1 COMPAT_RUNNER=pin COMPAT_WRITE_ESTIMATE=1 \
    uv run pytest tests/e2e/tests/test_intelligent_oracle_factory.py -m studionet -q -s -p studio_compat -p no:cacheprovider --tb=short
# Minimal reproduction of the headline failure (works with PyPI genlayer-py 0.19.2 too)
GLPY_REPO="$PWD" uv run python -I "$HERE/repro_fees_missing.py"
GLPY_REPO="$PWD" uv run python -I "$HERE/repro_fees_missing.py" --with-fees
