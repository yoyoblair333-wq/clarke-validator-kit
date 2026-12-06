# Pre-registration: is "v0.2.17" one executor or many?

Written 6 December 2026, before any diff between the executor source revisions was read. Committed and
pushed before `scripts/analyze.py` exists.

## Question

Every genvm-manager release from `v0.6.0-rc0` to `v0.6.0-rc19` ships an executor directory named
`v0.2.17`, the line that runs every contract pinned to a v0.2 runner (84% of the studionet sources in
this kit's runner-pins study). Two validators that both run "executor v0.2.17" may have installed
different manager releases. Is the code behind that label the same?

Read from git metadata and source only. No binary is run.

## Sources (pinned)

- genvm-manager tags `v0.6.0-rc0` .. `v0.6.0-rc19`: the `executors/v0.2.x` submodule commit of each.
- genlayerlabs/genvm-executor: those commits and the diffs between them (`git diff --name-status`,
  `--numstat`).
- The shipped `executor/v0.2.17/bin/genvm` sha256 per release, from `../runner-pins/data/releases/`.

## Already seen during exploration (reported as exploratory)

- The submodule commit differs between many consecutive releases; rc0 has no `executors/v0.2.x`
  submodule.
- The shipped v0.2.17 binary differs in 17 of 20 releases, including between rc7 and rc8, whose
  submodule commits I saw are equal.
- Commit subjects seen in a listing include a wasmtime bump.

## Hypotheses

- **H1** Between consecutive releases whose v0.2.x commit differs, at least one change touches
  executor runtime source (`executor/src/**` or `executor/crates/**`, excluding tests). Prediction: holds.
- **H2** At least one change modifies `Cargo.lock` lines for `wasmtime` crates. Prediction: holds.
- **H3** At least one change touches the files that encode or decode calldata, storage or results
  (paths containing `calldata`, `storage` or `result`). Prediction: holds.
- **H4** The runner registry the v0.2.17 line ships is unchanged across all those revisions (so
  contracts resolve the same runners). Prediction: holds.

## Negative controls

- **NC1** A pair of releases with the same submodule commit yields an empty diff.
- **NC2** The diff of a commit against itself is empty, and the classifier puts a planted
  `executor/src/x.rs` path in "runtime" and `executor/tests/x.rs` in "tests".

## Decision rules

Read as stated. All counts are recomputed by `verify.py` from committed data.
