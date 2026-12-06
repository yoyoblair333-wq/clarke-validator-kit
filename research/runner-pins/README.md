# Runner pins across 20 GenVM releases: what each upgrade keeps running, and what it drops

**In plain English.** Every Intelligent Contract names, in its first line, the exact runner it needs
(for example `py-genlayer:1jb45aa8…`). A validator can only execute the contract if the GenVM release
it has installed ships that runner. I took every published genvm-manager release, `v0.6.0-rc0` to
`v0.6.0-rc19`, streamed both tarballs, hashed every file inside (nothing was unpacked to disk or run),
and rebuilt each release's runner registries. Then I checked them against the runner pins in 2,736
studionet contract sources and in GenLayer's own docs, boilerplate, CLI and Studio.

**What a validator operator needs to know:**

- **The runners are intact.** All 718 runner archives in the 20 releases (51 distinct) match the
  content address in their file name, and every registry entry has its archive. Nothing is missing,
  nothing is extra.
- **The v0.2 line is frozen and safe.** Its registry files are byte-identical in all 20 releases
  (25 runners). The pin the docs, the boilerplate and 2,277 studionet contracts use
  (`py-genlayer:1jb45aa8…`) ships in every release. All 2,306 concrete pins seen on studionet ship in
  rc19; 2,294 ship in all 20 releases, and the other 12 (`kzybg95x…`, the v0.4 runner) since rc12.
- **rc18 removes the whole v0.3 executor line.** rc17 (the GenVM in node v0.6.1) ships three executor
  lines (`v0.2.17`, `v0.3.0`, `v0.4.0-rc1`); rc18 and rc19 ship two (`v0.2.17`, `v0.4.0`). Three runners
  that only v0.3 used go with it, including `py-genlayer:babwp9t3…`. Over its life the v0.3 line
  shipped three different `py-genlayer` runners (`9b8kjyda…` rc0–rc2, `5jycge4q…` rc3–rc8, `babwp9t3…`
  rc9–rc17); **none of them ships in rc18 or rc19**. A contract pinned to any of them gets
  "runner … is not installed" from an rc18+ executor. Before you move to a node release that bundles
  rc18 or later, run `python3 scripts/runner_pins.py diff v0.6.0-rc17 v0.6.0-rc19`.
- **The runner check happens at install, not at load.** The executor reads the runner archive by its
  path and does not re-hash it when a contract loads (`executors/v0.4.x/executor/src/rt/supervisor/actions.rs:616-639`).
  The content check lives in `genvm check`, which post-install runs through `manager check-install`
  only when it precompiles (`install/lib/python/post-install/__main__.py:372-378`,
  `implementation/src/manager/check_install.rs:40-70`). `runner_pins.py verify-tree` does the same
  check with the Python standard library, so you can run it from cron.

Pre-registered: [`PREREG.md`](PREREG.md) (commit `833dbe59`), pushed before the release history and the
pin census were analysed. Full tables: [`RESULTS.md`](RESULTS.md). Independent check: [`verify.py`](verify.py).

## Results against the pre-registration

| | Prediction | Result |
|:--|:--|:--|
| H1 content addresses | 100% match | **held**: 718 / 718 archive instances, 51 distinct archives, including one hard link in rc0 |
| H2 registry = archives | holds in every release | **held**: 0 missing, 0 unregistered, in all 20 releases |
| H3 fork labels never change | fails at least once | **failed, as predicted**: 7 runners move from `v0.3` to `v0.3\|v0.4` (rc12) to `v0.4` (rc18). My stated reason was wrong: `kzybg95x…` never moved; it first ships in rc12, under `v0.4` only |
| H4 studionet pins in rc19 | at least 84% | **held**: 2,295 / 2,295 concrete `py-genlayer` pins (100%); all 2,306 concrete pins of any runner ship in rc19 |
| H5 template pins in rc19 | docs, boilerplate, Studio v0.123.6 yes; Studio main no | **mostly held**: boilerplate and Studio v0.123.6 yes; Studio main no (`9b8kjyda…`, last shipped in rc2). Docs: 25 of 27 concrete pins yes; the two `py-lib-genlayermodelwrappers:…` pins name a runner no release ships (already reported in this kit's [docs-contracts-deployed](../../docs/docs-contracts-deployed/README.md), F2/F3) |
| NC1–NC4 | | all pass: 718/718 one-bit flips detected; the other encoding matches 0 archives; a planted pin ships in 0 releases; `:test` and `:latest` are classed as tag pins |

## Findings, with sources

1. **Two content-address encodings, chosen by directory.** Runners under `executor/<line>/legacy-runners/`
   (the v0.2 line) are named by Nix base32 of their sha256 (post-install's `digest_to_hash_id`); runners
   under `runners/` by GVM32, a Crockford base32 (`executors/v0.4.x/executor/crates/sdk-rs/src/gvm32.rs:11-31`).
   The extension does not decide it: rc0–rc2 ship v0.3 runners as `.tar` named by GVM32. In rc0 one
   v0.3 archive (`models-all-MiniLM-L6-v2:79b5161c…`) is a hard link to the v0.2 archive `0d1skbkx…`:
   the same bytes, named once in each encoding. Both names match.
2. **The v0.3 line churned, then left.** rc3 replaced all 10 v0.3 runners (`.tar` to `.zip`), rc9 replaced
   three, rc12 added the v0.4 line and shared 7 v0.3 runners with it, and rc18 removed v0.3 (table in
   RESULTS.md). The executor refuses an uninstalled pin with "runner `name:hash` is not installed" and a
   pin whose fork is not active with "… is not available on this network"
   (`executors/v0.4.x/executor/src/rt/supervisor/actions.rs:225-238`).
3. **Studio's default branch pins a runner last shipped in rc2.** The branch GitHub shows by default
   (`main` at `c9407295`, last commit 23 July 2026) pins `py-genlayer:9b8kjyda…` 33 times, plus
   `py-genlayer-multi:mgqted4j…` and `py-lib-genlayer-embeddings:kr2rb2dc…`, all rc0–rc2 only.
   The release tag `v0.123.6` pins `kzybg95x…`, which rc12–rc19 ship.
4. **Studio's tests call `kzybg95x…` a v0.3 runner.** `tests/unit/test_legacy_executor_selection.py:66`
   at `v0.123.6` names it `V03_GENLAYER`, and the fixture at lines 85-104 registers it in a
   `v0.3.0-rc11` line "shaped like genvm-manager v0.6.0-rc11". The published rc11 does not list it
   (its v0.3 `py-genlayer` is `babwp9t3…`); from rc12 on it is listed under `genvm/executor/v0.4` only.
   These unit tests build their own registry, so the label does not make them fail; it can mislead a
   reader about which executor line runs Studio's own examples.
5. **Tag pins.** 424 of the 2,736 studionet sources (15.5%) and the CLI's default template
   (`templates/default/contracts/football_bets.py:1` at `33964747`) pin `:test` or `:latest`, which the
   executor refuses outside debug mode (`actions.rs:190-196`). This was already reported by this kit's
   [replicate-genlayer-py](../replicate-genlayer-py/README.md) and
   [time-to-first-contract](../time-to-first-contract/README.md); it is listed here for completeness.

## The tool

```bash
cd research/runner-pins
python3 scripts/runner_pins.py releases                              # executor lines per release
python3 scripts/runner_pins.py check my_contract.py --release v0.6.0-rc19
python3 scripts/runner_pins.py diff v0.6.0-rc17 v0.6.0-rc19          # what an upgrade removes, adds, relabels
sudo python3 scripts/runner_pins.py verify-tree /path/to/genvm      # re-hash every installed runner
```

`check` exits 0 when every pin ships in the release, 1 when one does not (and says which release last
shipped it), 2 for a tag pin. `verify-tree` exits 1 on any mismatch or if it finds no runners. To add a
new release: `python3 -I scripts/fetch_release.py v0.6.0-rcN /tmp/work`, then `python3 -I scripts/analyze.py`.
Standard library only; 14 unit tests in `tests/`.

## What this does not show

- Which runners a live network actually activates. The bundled `genvm-chainforks.json` defines only a
  `dev` network in every release; real schedules come from the node, which I did not read.
- Whether any Bradbury or Clarke contract pins a v0.3 runner. The pin census covers studionet sources
  and official templates only; no chain was queried.
- That the archives are what Labs intended to build. A content address proves the file matches its
  name, not that the name is right.
- Nothing was executed: no GenVM binary, no Labs script. All rules above are read from source and cited.

## Reproduce

```bash
python3 -I verify.py                    # offline, from the committed data (all checks, under a second)
for i in $(seq 0 19); do python3 -I scripts/fetch_release.py v0.6.0-rc$i /tmp/rp; done   # several GB streamed, under 1 MB kept per release
python3 -I scripts/collect_pins.py data/template_pins.json NAME=COMMIT=DIR ...           # see RESULTS.md for the five checkouts
python3 -I scripts/analyze.py
```

## Files

| Path | What |
|:--|:--|
| `PREREG.md` | Hypotheses, controls and pinned sources, committed before the analysis |
| `RESULTS.md` | Per-release tables, upgrade steps, pin census |
| `data/releases/*.json` | One snapshot per release: archive sha256, every member's name, size, mode and sha256, parsed registries, manifest forks, chainforks |
| `data/template_pins.json` | Every `Depends` pin in the five official checkouts, with file and line |
| `data/results.json` | Everything `analyze.py` computes |
| `scripts/runner_pins.py` | The tool (encodings, `check`, `diff`, `verify-tree`) |
| `scripts/fetch_release.py`, `collect_pins.py`, `analyze.py` | Data pipeline |
| `tests/` | Unit tests, including Labs' own GVM32 vectors |
| `verify.py`, `MANIFEST.sha256` | Independent re-check and file hashes |

Source citations are to genvm-manager `v0.6.0-rc17` (`56341a44`) and its submodule `executors/v0.4.x`
(`441e5745`), genlayer-studio `v0.123.6` (`41c7366b`) and genlayer-cli `33964747`.
