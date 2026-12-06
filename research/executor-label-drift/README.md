# One label, twelve revisions: the "v0.2.17" executor across 20 GenVM releases

**In plain English.** Every genvm-manager release from `v0.6.0-rc0` to `v0.6.0-rc19` ships an executor
in a directory called `v0.2.17`. It is the executor that runs every contract pinned to a v0.2 runner,
which is most deployed contracts (2,277 of the 2,736 studionet sources in this kit's
[runner-pins](../runner-pins/README.md) study pin `py-genlayer:1jb45aa8…`). The name never changes. I
read which source commit each release builds it from, what changed between them, and the sha256 of the
binary each release ships. Nothing was run.

**What a validator operator needs to know:**

- **"v0.2.17" is 12 different source revisions** across the 19 releases that build it from the
  `executors/v0.2.x` submodule (rc0 has no such submodule), and **17 different binaries** across all 20.
- **9 of the 11 source changes touch executor runtime code**, not just tests or CI. Their commit
  subjects include "own leader public data encoding", "cross-major calls and host protocol rework",
  "adopt named fee buckets and calldata outputs" and "derive is_init from the presence of code".
- **The WebAssembly engine changed five times under the same label:** wasmtime 42.0.1 (rc1-rc5),
  48.0.1 (rc6-rc8), 48.0.3 (rc9-rc10), 48.0.8 (rc11-rc16), 48.0.10 (rc17-rc19), plus five rebases of
  the patches GenLayer applies to its vendored wasmtime.
- **rc17 swapped the timestamp library for message datetimes** ("replace chrono with jiff"). Labs'
  own comment on the new code says the output matches chrono "except that leap seconds and instants
  outside jiff::Timestamp's range are rejected as out of range"
  (`executor/crates/calldata/src/codec/rfc3339.rs:1-6` at `eb7488df`). The value is the message datetime
  the host supplies (`executor/src/wasi/preview1.rs:135, 280`), so this matters only at those edges;
  it is still a behaviour difference between an rc16 and an rc17 validator that both say "v0.2.17".
- **The runners did not change:** the v0.2.17 registry file is byte-identical in all 20 releases, so
  every release resolves the same v0.2 runners. What changed is the engine that runs them.
- **Same source, different binary.** Four commits were shipped by more than one release, and each time
  the binaries differ (rc7/rc8, rc9/rc10, rc18/rc19, and three different builds of one commit across
  rc11-rc15). Either the builds are not reproducible or something besides the submodule goes in.
- **Two steps rewrote history:** the rc4 commit is not an ancestor of rc5's, nor rc5's of rc6's.

So when two validators compare versions, "executor v0.2.17" says little. Compare the genvm-manager
release tag, or the sha256 of `executor/v0.2.17/bin/genvm`; [runner-pins](../runner-pins/) has the
sha256 of every release's binary. A mixed network (some validators on rc16, some on rc17) runs
legacy contracts on different engine builds; [replicate-genvm-rc17](../replicate-genvm-rc17/) found
execution hashes stable across three runs of one release, which says nothing about two releases.

Pre-registered: [`PREREG.md`](PREREG.md) (commit `dac16f21`). Tables: [`RESULTS.md`](RESULTS.md).
Check: [`verify.py`](verify.py).

## Results against the pre-registration

| | Prediction | Result |
|:--|:--|:--|
| H1 a change touches runtime source | holds | **held**: 9 of 11 source changes |
| H2 a change moves wasmtime in Cargo.lock | holds | **held**: 4 changes, five versions from 42.0.1 to 48.0.10 |
| H3 a change touches calldata/storage/result encoding paths | holds | **held**: 2 changes (rc1→rc2 calldata crate manifest; rc16→rc17 the new RFC 3339 codec) |
| H4 the v0.2.17 runner registry is unchanged | holds | **held**: 1 distinct sha256 in 20 releases |
| NC1 same-commit pairs give empty diffs | | pass (7 pairs) |
| NC2 self-diff empty; classifier sanity | | pass |

## Method

`scripts/collect.py` reads the `executors/v0.2.x` gitlink at each genvm-manager tag, then, in a clone of
genlayerlabs/genvm-executor, the commit date and subject, the wasmtime/cranelift/wasmparser versions in
`executor/Cargo.lock`, and `git diff --numstat` between consecutive commits. `scripts/analyze.py` sorts
each changed path into runtime (`executor/src`, `executor/crates`, not tests), vendored
(`.git-third-party/`), lock files, tests, and the rest. Binary hashes come from
`../runner-pins/data/releases/`, which hashed the published tarballs.

## What this does not show

- That any contract actually executes differently between two releases. That needs both executors run
  side by side on the same inputs; nothing was run here.
- Whether the node pins a specific manager release on a given network.
- Why binaries of the same commit differ (build ID, toolchain, flake inputs); only that they do.

## Reproduce

```bash
python3 -I verify.py          # offline, standard library; needs ../runner-pins/data for binary hashes (SKIP otherwise)
# rebuild: a genvm-manager clone with tags rc0..rc19 fetched, and a clone of genlayerlabs/genvm-executor
python3 -I scripts/collect.py GM_CLONE EXECUTOR_CLONE data/revisions.json
python3 -I scripts/analyze.py && python3 -I scripts/render_results.py
```

| Path | What |
|:--|:--|
| `data/revisions.json` | Per release: commit, date, subject, lock versions; per step: commit count, subjects, every changed path with line counts |
| `data/results.json` | Everything `analyze.py` computes |
| `scripts/` | `collect.py`, `analyze.py`, `render_results.py` |
