# Amendments to the pre-registration

Each entry is dated, says what changed and why, and whether any measured data had been seen.

## A1 (5 Dec 2026, before any measured data): the harness refuses a port it did not open

The first start of the run was stopped after about one minute, inside cell `R-C0-n1`, because a sidecar left over from the pilot was still listening on port 4444: the new sidecar could not bind, and the readiness check was answered by the old one. Nothing from that start was kept or looked at beyond the fact that the cell was running. `scripts/run_cells.py` now refuses to start when a sidecar port, the module port or a stand-in's port is already taken. The design, cells and rules are unchanged; the run was restarted from the first cell.

## A2 (5 Dec 2026, after the first no-fault cell): one render a second, F2 in rounds of five

The restarted run's first cell, `R-C0-n1` (no fault, one sidecar), finished with 185 of 200 renders correct and 15 `WEBPAGE_LOAD_FAILED` (page-load timeouts inside the sidecar), median 75 s per render. The machine was saturated: CPU 99% busy on average, load average up to 35 on 2 CPUs, with other jobs running on the same machine (compiler builds and a browser test suite). Issuing two renders a second, each opening a fresh page in Chromium, was more than one sidecar could serve under that load, so the no-fault control (NC1) failed for a reason that has nothing to do with failover.

Changes, in `prereg/amendments.json` (applied on top of the frozen `prereg/plan.json` by `scripts/run_cells.py` and `verify.py`):
- renders are issued one a second (was one every 0.5 s);
- F2 runs 40 rounds of 5 renders issued 0.2 s apart, with the kill 1.0 s into the round (was 20 rounds of 10, 0.05 s apart, kill at 0.75 s); the first render of a round is still in flight at the kill because the page server waits 1.0 s before answering.

A capacity check before this change (pilot P2, not data): 60 renders, one a second, one sidecar, no fault: 60 of 60 correct, median 1.58 s, max 2.68 s, load 8.3. The failed first attempt is kept in `data/aborted/R-C0-n1.attempt1.jsonl` and reported in `RESULTS.md`; it is not used for any hypothesis. Hypotheses, cells, controls and decision rules are unchanged. The machine's load is not under my control; every cell records CPU busy % and load next to its timings.
