# Replicating the GenLayer Labs fee-simulator tests

These are the reproduction scripts for the report [Replicating the Labs fee-simulator test suite](https://yoyoblair333-wq.github.io/clarke-network-dashboard/labs-tests-fee-simulator.html), run against [genlayerlabs/genlayer-fee-distribution-simulator](https://github.com/genlayerlabs/genlayer-fee-distribution-simulator) at commit `101c31e` (2 December 2026).

| File | What it does |
|---|---|
| `strict_invariants.py` | A pytest plugin. `check_all_invariants()` returns `(ok, violations)` and never raises, and the tests ignore that return value. This plugin makes it raise, so violations show up as failures. It doesn't edit any repo files. |
| `conservation_sweep.py` | An independent check, run on every graph path with N transitions, that Σcost = Σearned + appellant burns. |
| `probe_path_tests.py` | Shows that `test_last_500` checks 0 paths, and shows the round-count off-by-one. |
| `proposed-bond-invariant-fix.diff` | Prices every appeal type in the two bond invariants through `compute_appeal_bond()`. |
| `conservation_2_8.json` | Raw result: 1,472 paths, 0 failures. |

## Run

From the simulator repo root, inside its virtualenv:

```bash
python -m pytest -q -n auto                                              # 1083 passed, 5 skipped
PYTHONPATH=/path/to/this/folder:. python -m pytest -q -p strict_invariants -n 2   # 867 failed
python /path/to/this/folder/conservation_sweep.py 2 8                    # 1472 paths, 0 failures
python /path/to/this/folder/probe_path_tests.py
```
