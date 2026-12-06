# Pre-registration: runner pins across the published GenVM releases

Written 6 December 2026, before the release history (rc0 to rc16 and rc18) and the pin census were
analysed. Committed and pushed before `scripts/analyze.py` exists.

## Question

Every Intelligent Contract names the runners it needs in its header, for example
`# { "Depends": "py-genlayer:<hash>" }`. A validator can only execute the contract if the GenVM
release it has installed ships that exact runner, on an executor line whose fork is active. When an
operator upgrades GenVM, which pinned contracts keep running, and which stop?

This study answers that from the published release files alone. It executes no GenLayer code and no
downloaded binary: the tarballs are streamed, each member is hashed, and only small text files
(registries, manifests, configs) are kept.

## Sources (pinned)

- genvm-manager release tarballs `genvm-amd64-linux.tar.xz` and `genvm-universal.tar.xz`, tags
  `v0.6.0-rc0` to `v0.6.0-rc19`, from the project's GitHub release pages. Each archive's sha256 is
  recorded.
- genvm-manager `v0.6.0-rc17` source with submodules `executors/v0.2.x` `eb7488df`,
  `executors/v0.3.x` `09f6d4f7`, `executors/v0.4.x` `441e5745`, for the resolution rules and the
  content-address encodings (cited by file and line).
- Pin sources: the kit's committed `research/direct-mode-in-the-wild/data/sources.csv` (studionet
  contract sources, runner column only); genlayer-docs `a171ba9e`; genlayer-studio default branch
  `c9407295` and tag `v0.123.6` (`41c7366b`); genlayer-project-boilerplate `e685f1f1`; genlayer-cli
  `33964747`.

## Already seen during exploration (not pre-registered, reported as exploratory)

- The file lists of rc17 and rc19 differ: rc19 no longer ships the `v0.3.0` executor line or three
  runner archives that only it used.
- Every runner archive in the rc17 and rc19 universal tarballs matched its content address.
- genlayer-studio's default branch pins `py-genlayer:9b8kjyda…`, which neither rc17 nor rc19 ships.

## Hypotheses (for all 20 releases)

- **H1** Every runner archive in every release matches its content address: `.tar` archives as Nix
  base32 of sha256 (the `v0.2` legacy rule), `.zip` archives as GVM32 of sha256. Prediction: 100%.
- **H2** Within each release, every hash listed in an executor line's registry has a shipped archive,
  and every shipped archive is listed by at least one registry. Prediction: holds in every release.
- **H3** A runner hash keeps the same fork label in every release that lists it. Prediction: **fails**
  at least once (a hash moves between the `v0.3` and `v0.4` forks), because Studio's tests call
  `kzybg95x…` a v0.3 runner and rc17 lists it under `v0.4` only.
- **H4** Of the studionet sources with a concrete (non-tag) `py-genlayer` pin, at least 84% pin a hash
  that rc19 ships. Prediction: holds.
- **H5** Every concrete pin in the current official templates (docs, boilerplate, Studio `v0.123.6`)
  ships in rc19. Prediction: holds for docs, boilerplate and Studio `v0.123.6`; fails for Studio's
  default branch.

## Negative controls

- **NC1** One flipped byte in a runner archive's hash input is reported as a mismatch.
- **NC2** Encoding `.zip` archives with the Nix rule (and `.tar` with GVM32) matches 0 archives.
- **NC3** A planted pin that no release ships is reported as shipped by 0 releases.
- **NC4** `:test` and `:latest` pins are classified as tag pins, not as missing hashes.

## Decision rules

H1/H2 hold only at 100%. H3 holds only if no hash changes label. H4 and H5 are read as stated.
Everything is recomputed by `verify.py` from the committed data, standard library only.
