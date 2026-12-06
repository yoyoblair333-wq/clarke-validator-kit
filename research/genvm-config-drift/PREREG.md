# Pre-registration: which GenVM config mistakes does a validator find out about?

Written 6 December 2026, before the comparison and the typo corpus were run. Committed and pushed
before `scripts/analyze.py` exists.

## Question

A validator operator edits four YAML files to run GenVM: `genvm-module-llm.yaml`,
`genvm-module-web.yaml`, `genvm-manager.yaml` and the executor's `genvm.yaml`. Three descriptions of
those files exist: the Rust structs that actually load them, Labs' JSON schema
(`docs/schemas/default-config.json`, which each shipped YAML names in its `$schema` line for editors),
and the shipped defaults themselves. Do the three agree, and when an operator mistypes a key, does
anything tell them?

Everything here is read from source and from the published release files. No GenVM binary and no Labs
script is run. What a loader does with an unknown or missing key is taken from serde's documented
behaviour: without `#[serde(deny_unknown_fields)]`, unknown fields are ignored; a missing field is an
error unless it has `#[serde(default)]` or is an `Option` without a custom deserializer.

## Sources (pinned)

- genvm-manager `v0.6.0-rc17` (`56341a44`), submodule `executors/v0.4.x` (`441e5745`): the structs
  listed in `scripts/extract_rust.py` and `docs/schemas/default-config.json`.
- The shipped YAML files of the published rc17 release (`genvm-amd64-linux.tar.xz`, sha256
  `e3066713…24d9`), and of rc19 for the "what changed" check.

## Already seen during exploration (reported as exploratory)

- The schema's provider enum includes `simulator`; the Rust `Provider` enum has no such variant.
- None of the three module config structs (LLM, web, manager) carries `deny_unknown_fields`; one
  executor struct (`FeesBucketConfig`) does.
- The shipped YAML `$schema` lines point to the `genlayerlabs/genvm` repository at tag
  `v0.6.0-rc17`; I have not checked whether that URL resolves.

## Hypotheses

- **H1** For every section (llm, web, manager, genvm), the set of key paths the Rust structs accept
  equals the set the schema describes. Prediction: **fails** for at least one section.
- **H2** Every key in the shipped rc17 defaults is a key the Rust loader reads. Prediction: holds.
- **H3** In a typo corpus (each non-map key of the shipped defaults mutated three ways: one letter
  dropped, two adjacent letters swapped, a hyphen for an underscore or the reverse, skipping mutations
  that produce another valid key), at least 50% of typos in the module files are **silently ignored**
  by the loader (the misspelled key is dropped and a default is used). Prediction: holds.
- **H4** Labs' schema, used as an editor would, flags fewer than half of the typos the loader ignores.
  Prediction: holds.
- **H5** The `$schema` URL in the shipped files returns HTTP 200. Prediction: **fails** (no such tag in
  that repository).

## Negative controls

- **NC1** The unmutated shipped files produce 0 findings in the linter.
- **NC2** A typo in a `deny_unknown_fields` struct is classed as rejected, not ignored.
- **NC3** Removing a required key is classed as rejected.
- **NC4** A provider value outside the Rust enum is flagged by the linter.

## Decision rules

Read as stated. Every count is recomputed by `verify.py` from the committed data, standard library only.
