# Two webdrivers, one render: the sidecar failover in GenVM v0.6.0-rc19, tested against six sidecar faults

**In plain English:** GenVM `v0.6.0-rc19` (4 Dec 2026) lets a validator run two or more webdriver sidecars, and retries a failed render once on the next one. I broke one sidecar in six ways and sent 200 renders through the real rc19 web module for each case. **With two sidecars, a sidecar that is stopped, killed mid-render or answering 500 cost 0 renders out of 200. A sidecar that hangs (frozen, or alive but slower than the 300 s client timeout) still cost about half: 108 and 109 of 200 abstained, each after a full 300 s wait, and with three sidecars about a third (65 of 200).** The reason is in the source: the first sidecar is picked at random and a timeout is not retried. A small Lua patch that gives the first sidecar half of the 300 s budget and retries a timeout on the next one brought the hang cases to 0 of 200, at the cost of ~150 s answers for those renders. Validators cannot use any of this yet: nodes ship rc17. The operator kit for the day they can is in `operator/`.

Independently checkable: the faults, cells, hypotheses, controls and the patch were committed before the first measured render (`PREREG.md`, sha256 `7a07afedb8451eaa1ba73f60203130c7487fb3fc1b8cb0dff9bd2c8fbf3cc9e5`, commit `4f104093`). `python3 -I verify.py` recomputes every number from `data/` with the standard library only. Four dated amendments are in `PREREG_AMENDMENTS.md`, and one pre-registered control failed (NC3, below). Studionet: 0 transactions.

## Headline numbers (two sidecars, 200 renders each)

| Fault on one sidecar | rc19: abstained | with the patch |
|:--|--:|--:|
| none | 0 | 0 |
| stopped (F1) | 0 | 0 |
| killed mid-render (F2) | 0 | 0 |
| answers 500 (F3) | 0 | 60 (first run, healthy sidecar overloaded; re-run 0, see NC3) |
| frozen, `docker pause` equivalent (F4) | 108 (47-61%) | 0 |
| slow, 450 s per render (F5) | 109 (48-61%) | 0 |
| both down (F6) | 200 | 200 |

All 26 cells, with intervals, times and CPU load: [`RESULTS.md`](RESULTS.md).

## Verdicts

- **H1 supported.** Crashes fail over: 0 of 200 lost under F1, F2, F3 with two sidecars.
- **H2 supported.** Hangs do not: F4 and F5 each cost about half (intervals contain 50%).
- **H3 supported, in part.** A frozen sidecar stays in the pick list (abstentions in every quarter of the cell; 1/n for n = 2 and 3). Whether the kit's watchdog then restarts it was not tested on Docker here; a simulated glv-chaos run says the kit's watchdog, which watches one container by name, never would.
- **Negative controls.** NC1 (no fault: 200/200 in every configuration) and NC2 (one stopped sidecar: 200/200 abstain) pass. **NC3 failed:** the patched F3 cell lost 60 renders because the healthy sidecar itself broke down while the shared machine's load hit 72 (no render timed out, so the patched code path never ran); a single re-run gave 200/200. Both runs are reported.
- **Patch: not supported as pre-registered.** 0 abstentions under F4 and F5 as predicted, but 31 of 96 retried renders under F5 took longer than the pre-registered 165 s (max 181 s).

## Method (short)

- **Release under test:** `genvm-amd64-linux.tar.xz` of `v0.6.0-rc19` (sha256 `76bd5554...eed6`); source pin `genvm-manager` `81ffbf0` (its web path is byte-identical to rc19).
- **Driver:** each render is one connection to `genvm-modules web` over its own wire protocol, encoded with the manager's Python test-host codec, so the sidecar choice, retry, timeout and error classes are the release binary's (`scripts/wire.py`, `scripts/run_cells.py`).
- **Sidecars:** the `81ffbf0` webdriver, run as processes with Chromium; faults by signals (SIGTERM/SIGKILL/SIGSTOP) and by local stand-ins on the sidecar's port (500, slow proxy). Control page served locally on an address the webdriver's SSRF guard accepts; no external page is rendered.
- **Pacing:** 200 renders per cell, one a second, open-loop; CPU busy % and load stored with every render.

## Files

- `PREREG.md`, `PREREG.sha256`, `PREREG_AMENDMENTS.md`, `prereg/plan.json`, `prereg/rules.json`, `prereg/amendments.json`
- `scripts/` (`run_cells.py`, `wire.py`, `fixtures.py`, `test_patch.py`), `pages/control.html`
- `data/cells/` (26 cells, one JSON line per render), `data/rerun/` (A4), `data/aborted/` (the A2 attempt), `data/patch_tests.json`, `data/chaos_tests.txt`
- `results/summary.json`, `results/table.md` (written by `verify.py --write`), `RESULTS.md`
- `patch/` (Lua patch for Labs, with the rc19 file), `operator/` (compose override, config line, multi-sidecar watchdog, tests, `OPERATOR-NOTE.md`), `chaos/` (glv-chaos patch and its test runner)
- `MANIFEST.sha256`

## Reproduce

```bash
python3 -I verify.py                 # offline, standard library only; add --run-chaos to re-run the glv-chaos suite
# measurement (needs the rc19 release tarball extracted, a genvm-manager 81ffbf0 checkout, node 22 and Chromium):
#   cd <genvm-manager>/webdriver/src/prj && npm ci && npx tsc
#   ip addr add 192.88.99.75/32 dev lo
#   python3 -I scripts/run_cells.py --release <rel> --manager-src <genvm-manager> --webdriver <prj> --out data/cells
#   python3 -I scripts/test_patch.py --release <rel> --manager-src <genvm-manager>
bash chaos/run_tests.sh <kit checkout>
```

## Related

A separate report about the shared webdriver went privately to the GenVM maintainers. This folder is only about what happens when an operator's own sidecars fail.
