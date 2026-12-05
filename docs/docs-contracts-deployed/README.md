# Every contract in the GenLayer docs, deployed: 8 of the 22 complete examples do not work as written

**In plain English:** the GenLayer documentation contains 51 Python code blocks that define an
Intelligent Contract. 22 of them are complete files a builder can copy and deploy; the other 29 are
fragments. I deployed each of the 22 complete blocks on Studionet exactly as written and called the
methods the page tells you to call. **14 work. 8 do not:** three cannot even be deployed (one page
indents the whole file by three spaces; two pages name a runner library that does not exist), one
example has its logic inverted (the "Wizard of Coin" loses the coin precisely when it refuses to
give it away), two cross-contract snippets are cancelled because the page never mentions that a
transaction which sends a message needs a message fee budget, and two GitHub examples can never
reach agreement because validators compare whole web pages that differ on every request. Each
failure has a corrected block; the three that could not deploy were redeployed after correction and
now work on Studionet. A docs patch fixes all of it, and a drop-in CI script keeps it fixed.

Independently verified: the extraction rule, every call, every expected result and every prediction
were written down and committed before the first run ([PREREG.md](PREREG.md), commit `b79ccec`;
two dated amendments in [PREREG_AMENDMENTS.md](PREREG_AMENDMENTS.md), commits `4759111` and
`3406f95`, each made before the runs they affect). `python3 -I verify.py --fetch-docs` re-extracts
all 51 blocks from the pinned docs and re-derives every number below from the raw logs, with the
standard library only (29/29 checks with the docs, plus 2/2 negative-control self-tests).

## Headline results

| | |
|:--|:--|
| Code blocks with `gl.Contract` in genlayer-docs `264e880` | **51** in 28 files: **22 complete**, 29 fragments |
| Complete blocks that work on Studionet as written | **14 / 22** |
| …fail to deploy | 3 (B16, B29, B32) |
| …run, but the result contradicts the page | 1 (B17) |
| …cancelled / no agreement | 4 (B10, B13: no message fee budget; B02, B06: whole-page `strict_eq`, web-dependent) |
| Hypothesis "≥ 10% (≥ 3) of complete blocks fail" | **Holds**: 6/22 = 27% on the pre-registered primary count (web failures excluded); 8/22 counting everything |
| Pre-registered per-block predictions correct | 19 / 22 (B10, B13, B17 were predicted to work) |
| Corrected blocks redeployed on Studionet | **3 / 3 work** (B16, B29, B32) |
| Fragments that work (wrapped, lint + Direct Mode) | 17 / 29; 4 of the 12 others (B20, B21, B22, B36) fail only on a linter rule that Studionet shows is wrong |
| Negative controls | 4 / 4 (known-good contract works; planted syntax error fails to deploy; one changed docs character is detected; one tampered log line is detected) |
| Studionet transactions | **55** (budget 55): 44 in the main run (25 deploys, 19 writes), 5 in the B12/B13 re-run, 6 for corrections |

Full per-block table with transaction hashes: [results/RESULTS.md](results/RESULTS.md)
(machine-readable: [results/results.json](results/results.json)).

## What fails, where, and the fix

Line numbers are in genlayer-docs at `264e880`. Every fix is in [docs_patch/genlayer-docs-contract-blocks.patch](docs_patch/genlayer-docs-contract-blocks.patch)
(10 files; `git apply --check` passes on the pinned commit) and as a whole file in [corrections/](corrections/).

| # | Block | Page and lines | What happens on Studionet | Cause | Fix | Fix verified |
|:--|:--|:--|:--|:--|:--|:--|
| F1 | B32 | `developers/intelligent-contracts/introduction.mdx:39–55` | Deploy fails: `invalid_contract runner absent` (tx `0x3b764f40…ccc93d`) | Every line of the block is indented by three spaces, so the `Depends` header is not on column 0 and Python sees an unexpected indent | Remove the indentation | Studionet: deploy + read + write + read all as documented (tx `0xf09055cb…1bb19e`, `0x7a84ed5a…4dc2ab`) |
| F2 | B16 | `developers/intelligent-contracts/examples/vector-store-log-indexer.mdx:12, 18, 39` | Deploy fails: `invalid_contract` (tx `0x3e0cfb2f…7feacc`) | The header asks for `py-lib-genlayermodelwrappers:1jb45aa8…`, which is py-genlayer's hash reused; no such runner exists. The library is `py-lib-genlayer-embeddings`, imported as `genlayer_embeddings` | Runner `py-lib-genlayer-embeddings:09h0i209…` (the one in the same GenVM v0.2.16 bundle as `1jb45aa8…`, with the 3-parameter `VecDB` the page uses), `import genlayer_embeddings`, `from genlayer_embeddings import VecDB` | Studionet: deploy, `get_closest_vector` → `None`, `add_log`, then the nearest log is id 1 (tx `0xf9daffe6…7f6afe`, `0xc2af84ce…766c0c`) |
| F3 | B29 | `developers/intelligent-contracts/features/vector-storage.mdx:39, 45, 59, 65` | Deploy fails: `invalid_contract` (tx `0x1700b039…12296b`) | Same runner as F2, and `typing` is used but never imported | As F2, plus `import typing` | Studionet: deploy, `add_log`, nearest log is id 1 (tx `0x17a9bede…bd0f3e`, `0x6400381f…dc1e3b`) |
| F4 | B17 | `developers/intelligent-contracts/examples/wizard-of-coin.mdx:59` (`self.have_coin = result`) | The wizard refuses ("give_coin": false in the leader's output), and `get_have_coin()` then returns `False` (tx `0x26a02b08…669633`). The page says a wizard that keeps the coin still has it (`:104`) | The method stores `give_coin` into `have_coin`: the logic is inverted | `self.have_coin = not result` | Offline (post-hoc, Direct Mode with an un-pre-parsed LLM reply): original True → False, corrected True → True ([data/posthoc_b17.json](data/posthoc_b17.json)). Not redeployed: budget |
| F5 | B10 | `developers/intelligent-contracts/examples/snippets.mdx:25–68` (Factory) | `create_market` is **cancelled** (`CANCELED`, `max_recovery_cycles_exceeded`) although the leader succeeded (tx `0xbd159119…2f01e3`) | The write emits a message (the child deployment); the transaction was sent with a plain fee estimate, so its message fee budget was 0 | Code unchanged. The page gains a warning that a message-emitting write needs a message fee budget, estimated from a simulation (`estimate_transaction_fees_for_write` / `estimateTransactionFeesForWrite`, as `decentralized-applications/writing-data.mdx:13–45` already explains) | Read-only: the simulation-based estimate for this exact call asks for 1 message allocation with a 0.12 GEN budget; the plain estimate has 0; a non-emitting control (B14 `update_storage`) gets 0 ([data/fee_probe.json](data/fee_probe.json)). Not re-sent: budget |
| F6 | B13 | `snippets.mdx:208–234` (Write to Another Contract) | `bump_untyped` cancelled the same way (tx `0x22a31ee0…088fb3`) | Same as F5 (an `emit` message) | Same warning in that section | Same probe as F5 |
| F7 | B02, B06 | `examples/fetch-github-profile.mdx:10–34`, `examples/github-profile-summary.mdx:10–53` | `UNDETERMINED`, validators vote `disagree` (tx `0x9c393874…b3fec1`, `0x0fbbf06b…130736`) | `strict_eq` over a whole live GitHub page: validators fetch it separately and never get identical bytes. The page says "All nodes will agree on the same content" (`:92`). B05, which compares a number extracted from the same page, reaches agreement | Prose: the claim is corrected and a note points to the extract-a-value pattern (code left as is, labelled web-dependent as pre-registered). Also fixes `:99`, which describes a `mode="text"` argument the code does not use | Web-dependent; excluded from the primary count |

**Fragments** (wrapped with a header and imports, linted and run in Direct Mode; never counted in the
hypothesis):

| Block | Page and lines | Problem | Fix (verified in Direct Mode and lint) |
|:--|:--|:--|:--|
| B23 | `features/storage.mdx:65–77` (line 76) | `DynArray[u32]()` raises `this class can't be instantiated by user` | `gl.storage.inmem_allocate(DynArray[u32], [])` |
| B38 | `tooling-setup.mdx:105–119` (lines 114–115) | `get_data(self, addr: Address)` called with an address string fails inside `TreeMap.get` (`assert isinstance(r, Address)`) | take `addr: str` and look up `Address(addr)`, as the other pages do |
| B41 | `types/address.mdx:116–146` (lines 134, 140) | The comment says balances "default to zero for missing keys"; `get_my_balance()` returns `None` | `.get(..., u256(0))` |

## Findings about the tools (incidental)

1. **The linter rejects a class named `Contract`.** genvm-lint 0.11.1-rc.2 (with the item-27 patch)
   reports `E105 No contract class found` for every block whose class is called `Contract` (B19–B23,
   B28, B31, B36, B37). B31 and B37 are complete blocks with that class name, and both deploy and
   run on Studionet (tx `0x233fc224…e606f5`, `0x294e27cb…038806`). So the docs are right and the rule
   is a false positive. It is the only lint error under W2 for B20–B23 and B36.
2. **The linter passes a file GenVM rejects.** Comment lines directly under the `Depends` header make
   GenVM fail the deployment with `invalid_contract runner malformed` (this folder's own helper,
   tx `0x91def47e…fa9fe0`; GenVM reads every leading `#` line as runner JSON, as
   `tools/glsourcify` README finding 4 describes). Both linters report the file as clean.
3. **Stock genvm-lint 0.11.0 reported `E101` for all 82 files it checked, including the known-good
   control**, because the newest GenVM bundle in its cache (`v0.6.0-rc3`) does not contain the
   `py-genlayer:1jb45aa8…` runner that the docs pin. The patched linter falls back to the bundle that
   has it. Setting `GENVM_VERSION=v0.2.16` fixes it (the control then passes), but the same setting
   makes 0.11.1-rc.2 look for a bundle file name it cannot find offline, so the CI script retries
   with the pin only when the first check reports `E101`. Observed with a shared cache, not on a
   fresh machine.
4. **Direct Mode agreed with Studionet on 12 of the 22 complete blocks.** It cannot see F5/F6 (no
   message fees), F7 (web content is mocked) or the upgrade in B24 (code is not swapped), and its
   parsing of JSON-looking mocked LLM replies (already documented in
   `research/direct-mode-fidelity`, "R…" table) breaks B09 and B17. The linter's validate layer was
   the more useful offline check for the deploy failures (F1–F3 all flagged).
5. **Storage read in a non-deterministic block.** B09 (prediction market) reads `self.team1` etc.
   inside its `nondet()` function. It works, with the runtime warning `Reading storage in nondet mode
   is not supported`; `first-intelligent-contract.mdx:8` says storage is inaccessible there. B09 also
   assigns two undeclared fields (`self.winner`, `self.score`), which `first-contract.mdx:43-44` says
   are discarded. Neither stops the documented call; both are left for the maintainers.

## How GenLayer can adopt this

1. **Apply the docs patch.** `git apply docs_patch/genlayer-docs-contract-blocks.patch` on
   genlayer-docs (10 pages; 7 code blocks, 5 prose edits; plain Markdown and existing `Callout` usage only).
2. **Add the CI check.** Copy [ci/check_docs_contracts.py](ci/check_docs_contracts.py) to
   `scripts/` and [ci/github/docs-contracts.yml](ci/github/docs-contracts.yml) to
   `.github/workflows/`. On every pull request that touches `pages/`, it extracts each changed
   contract block (same rule as here), lints it with genvm-lint, deploys it in genlayer-test Direct
   Mode and runs any calls listed in `scripts/docs-contracts.json`; a manual run can also deploy the
   complete blocks on Studionet with a test key. It writes a table to the job summary and fails on a
   broken complete block. It is standard library only, and a missing tool is reported as `SKIPPED`,
   never as a pass. Per-block constructor arguments, mocks and the defect-revealing calls are in
   [ci/docs-contracts.json](ci/docs-contracts.json) (generated by `scripts/make_ci_config.py`).
   **On the pinned docs it fails 7 blocks** (B16, B17, B23, B29, B32, B38, B41:
   [results/ci_original.txt](results/ci_original.txt)); **on the patched docs it passes all 51**
   (exit 0: [results/ci_patched.txt](results/ci_patched.txt)). The consensus-level failures (F5–F7)
   show up only in the optional Studionet step.
3. **Linter:** treat a class named `Contract` like any other `gl.Contract` subclass (finding 1), and
   flag comment lines inside the leading header block (finding 2).
4. **Snippet pages that emit messages** should link the fee page next to the code, as the patch does.

## Limitations

- **Budget.** 55 Studionet transactions. The B17 fix and the B10/B13 message-fee explanation are
  verified offline and by a read-only simulation, not by re-sending; the post-hoc probe of
  `E106 __init__ is absent` (fragments B27, B34, B35 have no `__init__`) was not run, so whether
  GenVM needs `__init__` is untested here.
- **One run per block.** LLM and web blocks were run once. B07, B08, B09, B11 and B17's leader output
  may vary; F4 does not depend on it (the inversion is in deterministic code, and the leader's
  output in the log shows a refusal).
- **Web-dependent blocks** depend on live pages (GitHub, BBC, example.com/org) at the time of the run.
- **B12/B13 first attempt void.** The helper contract they need failed to deploy (finding 2); they
  were re-run with a fixed helper (amendment 2). Both attempts are in `data/`.
- **Fragments are judged offline only** (lint + Direct Mode), and Direct Mode has known fidelity gaps.
- **Arguments not given by a page were chosen** (`octocat`, `https://example.com/`, and so on); they
  are listed in `prereg/cases.json` and carry no docs reference.
- **Direct Mode environment.** `numpy` and `protobuf` (needed by the embeddings library) were added
  to the Direct Mode environment before the corrections were run; the pre-registered Direct run did
  not have them. The original B16/B29 fail earlier, on the missing `genlayermodelwrappers` module,
  either way.
- **Docs build not run.** The patch was checked with `git apply --check`; the site build was not run.
- Studionet ran Studio at an unrecorded version on 5 Dec 2026; results may change with later releases.

## Reproduce

```bash
git init -q docs && git -C docs fetch -q --depth 1 https://github.com/genlayerlabs/genlayer-docs.git \
    264e880c4b432e29166db62d8d6d6266b65ebfd5 && git -C docs checkout -q FETCH_HEAD
python3 -I scripts/extract.py docs --out blocks > data/blocks.json     # 51 blocks, 22 complete
python3 -I scripts/cases.py --check                                      # frozen plan unchanged
python3 -m venv lintp && lintp/bin/pip install <genvm-linter @ 82ce635 + research/genvm-lint-ground-truth patch>
python3 -m venv venv29 && venv29/bin/pip install genlayer-test==0.29.2
python3 -I scripts/run_lint.py --patched lintp/bin/genvm-lint --stock genvm-lint
python3 -I scripts/run_direct.py --py venv29/bin/python
<venv with genlayer-py 0.19.2>/bin/python -I scripts/run_studionet.py                # key role docs-contracts-deployer
<same>/bin/python -I scripts/run_studionet.py --set rerun
<same>/bin/python -I scripts/run_studionet.py --set corrections --only B16,B29,B32
<same>/bin/python -I scripts/fee_probe.py                                            # read-only
venv29/bin/python -I scripts/posthoc_b17.py
python3 -I scripts/analyze.py && python3 -I scripts/make_patch.py docs
python3 -I verify.py --docs docs && python3 -I verify.py --selftest --docs docs
```

## Files

| Path | What |
|:--|:--|
| `PREREG.md`, `PREREG_AMENDMENTS.md`, `prereg/` | Pre-registration (rule, per-block plan `cases.json`, hashes), two amendments |
| `blocks/` | The 51 extracted blocks, verbatim |
| `controls/`, `helpers/` | Negative controls NC1/NC2; the Token/Counter helper for B12/B13 (v1 failed, v2 used) |
| `scripts/` | `extract.py`, `cases.py`, `common.py`, `run_lint.py`, `run_direct.py` + `direct_block.py`, `run_studionet.py`, `fee_probe.py`, `posthoc_b17.py`, `analyze.py`, `make_patch.py`, `make_ci_config.py` |
| `data/` | Raw logs: `lint*.jsonl`, `direct*.jsonl`, `studionet.jsonl`, `studionet_rerun.jsonl`, `studionet_corrections.jsonl`, `fee_probe.json`, `posthoc_b17.json`, `direct_attempt1.jsonl` (before amendment 1) |
| `results/` | `RESULTS.md`, `results.json`, CI runs on the original and patched docs |
| `corrections/`, `docs_patch/` | Corrected blocks and the docs patch |
| `ci/` | Drop-in CI script and draft GitHub Actions workflow |
| `verify.py`, `MANIFEST.sha256` | Independent re-derivation; file hashes |
