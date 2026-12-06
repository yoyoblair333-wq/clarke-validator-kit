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

## A3 (5 Dec 2026, during the run): a sidecar restart between F2 rounds is retried

During `R-F2-n2`, the restart of sidecar A before one round did not pass its readiness render within 60 s (Chromium reported navigation errors), and the harness stopped. The cell's records are written only when a cell ends, so nothing from the partial cell exists or was looked at; the finished cells before it were kept. Four restarts in a row right after, by hand, each came up in 4-6 s, so the failure was transient. The harness now retries a restart that does not come up, up to three times, and records the number of retried restarts in the cell's metadata (`sidecar_restarts_retried`). A restart happens between rounds, never while renders are in flight, so this changes no measured render. The run was resumed at `R-F2-n2`.

## A4 (5 Dec 2026, after all 26 cells): one re-run of `P-F3-n2`, reported beside the pre-registered result

`P-F3-n2` (patched script, two sidecars, sidecar A answering 500) ended 118 ok, 60 abstain, 22 `WEBPAGE_LOAD_FAILED`, so NC3 fails as pre-registered, and that is the verdict recorded. The failures were on the healthy sidecar B, not on the retry: the first 50 renders were all correct; then B itself answered 5xx or could not open pages (its log: 40 failed renders, 12 "could not open a page", a browser rotation), while the machine's load average reached 72 on 2 CPUs. None of the 200 renders timed out, so the one behaviour the patch changes (a timed-out first attempt) never happened in this cell. I re-ran the cell once, unchanged, when the load had dropped: 200 of 200 correct, 103 retried from A. The re-run is in `data/rerun/P-F3-n2.jsonl`; `verify.py` reports NC3 both ways and never replaces the pre-registered cell with it.

## Note on where A1-A3 were committed

A1 and A2 (`PREREG_AMENDMENTS.md`, `prereg/amendments.json`, the harness change) were pushed before any of the 26 cells finished, inside another folder's commit `71367f89` on the same branch, which picked up files I had staged. The content is the same as written here; that commit was left as it is.
