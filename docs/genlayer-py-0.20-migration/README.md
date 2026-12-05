# genlayer-py 0.20 migration guide, with every break proven on Studionet

**In plain English:** `genlayer-py` 0.20.0rc1, the release candidate on PyPI, breaks some Python code written for 0.19.2, and there is no migration page. This folder lists 8 changes that can break existing code and 2 more already waiting on `main`. Each one has a "before" snippet and an "after" snippet. Every snippet was run against GenLayer Studionet on 0.19.2, on 0.20.0rc1 and on the current `main`. Each "before" works on 0.19.2 and fails on the new version with the error shown on the page. Each "after" works on all three versions. The page is ready to submit to `genlayer-docs`, and it passes that repo's own build.

Independently verified: the change list comes from automated diffs of the two PyPI wheels, not from the changelog, and a checker re-proves every claim from the recorded evidence (`python3 -I scripts/check.py`).

## Results

| Pre-registered check ([PREREG.md](PREREG.md)) | Result |
|:--|:--|
| P1: every API-diff entry classed BREAKING is on the page | **88 / 88** (14 rows for 0.19.2 → rc1, 74 for rc1 → `main`). 74 rows are named in the section that covers them; 14 rows are explained under "Flagged by the API diff, but not breaking" (2 reasons). |
| P2: each "before" passes on 0.19.2 and fails on the new version with the quoted error | **10 / 10** |
| P3: each "after" passes on 0.20.0rc1 | **10 / 10**. All 10 also pass on 0.19.2 and `main`, so each fix can ship before the upgrade. |
| P4: live deploy, write and read on Studionet for each version | **pass**: 9 transactions, all `ACCEPTED`. |
| P5: AST scan finds no public name that the `inspect` view missed | **0 missing, 0 import failures** |
| P6: existing docs snippets that fail on 0.20.0rc1 | **0 of 58** (code blocks, generated signatures, enum values). One stale install note was found and is fixed in the patch. |
| P7: negative controls caught | **6 / 6** |
| Snippet outcomes matching the expectations committed before the first run | **60 / 60** (20 snippets × 3 versions) |
| `genlayer-docs` `npm run build` with the patch applied | **exit 0**. The page is prerendered at `/developers/genlayer-py-0-20-migration` ([data/docs_build.txt](data/docs_build.txt)). |

### The breaks (0.19.2 → 0.20.0rc1)

| # | Change | What a 0.19.2 user sees on 0.20.0rc1 |
|:--|:--|:--|
| 1 | `testnet_asimov` preset removed | `ImportError` |
| 2 | `calldata.encode` / `decode` / `to_str`: first argument positional-only | `TypeError` |
| 3 | Decoded bytes are `bytes`, not `memoryview` (this includes `read_contract` results) | `AttributeError: 'bytes' object has no attribute 'tobytes'` |
| 4 | `bytearray` / `memoryview` arguments are sent as bytes, not as a list of ints | The contract receives a different type. On Studionet, the same `set_blob(bytearray)` write finished `FINISHED_WITH_ERROR` on 0.19.2 and `FINISHED_WITH_RETURN` on 0.20.0rc1. |
| 5 | `ContractMethod` is a `TypedDict` | `TypeError` from `isinstance()` |
| 6 | Calldata errors are `EncodingError` / `DecodingError` with new messages | Code that matches the message text breaks. `except GenLayerError` still works. |
| 7 | A client with no account raises `GenLayerError` | Code that catches `AttributeError` stops catching the error |
| 8 | An RPC reply without `result` raises `GenLayerError` | Code that catches `KeyError` stops catching the error |

Coming after rc.1 (on `main` @ `38dc2be`, not yet released): (9) the client no longer subclasses web3 `Eth`, so 59 members such as `client.get_balance` and `client.block_number` are gone; `client.w3.eth.*` works on every version. (10) Chain presets are slotted dataclasses, so you can no longer add extra attributes to them.

### What this corrects in the original brief

- **Only 2 of the 6 "breaking" commits are in this upgrade.** `bc04db8` (fees and wait-for-decided), `6bfa86a` (fee callKey sentinel) and `ef36623` (`"method"` → `""`) are already ancestors of `v0.19.2`. `adcc6be` (calldata) and `b5bf548` (Asimov) are in rc.1. `38dc2be` (Web3 composition) landed on `main` after the rc.1 tag and is **not** in the 0.20.0rc1 wheel.
- **Clarke does not need 0.20.** `testnet_clarke` is already in 0.19.2, which was cherry-picked on 26 Nov.
- **The diffs found 4 breaks that the changelog does not list:** items 5 to 8 above. The changelog does list items 1 to 4, but not that item 3 also changes `read_contract` results, or that item 4 makes a `bytearray` write that used to fail now succeed.

## How it was done

1. Both wheels were downloaded from PyPI and pinned by SHA-256. Each wheel is byte-identical to `git archive` of its tag. Both are installed in separate venvs with the same `web3==8.0.0`. `main` was installed from git at `38dc2be`.
2. [scripts/api_snapshot.py](scripts/api_snapshot.py) snapshots the public API in each venv with `import` + `inspect` (every module, name, signature, parameter kind, default, class member and base) and separately with an AST scan.
3. [scripts/api_diff.py](scripts/api_diff.py) classifies every difference as BREAKING, ADDITIVE, TYPING (annotation only) or INCIDENTAL (re-imported helpers) by rules fixed in PREREG.md. Output: [API_DIFF.md](API_DIFF.md) and [API_DIFF_rc1_to_main.md](API_DIFF_rc1_to_main.md).
4. `inspect` cannot see behaviour, so two more passes look for it:
   - [scripts/behaviour_probe.py](scripts/behaviour_probe.py) feeds 25 values through `encode`, `decode` and `to_str` on each version and compares the bytes, the decoded types and the exceptions.
   - [scripts/ast_body_diff.py](scripts/ast_body_diff.py) strips annotations, imports and docstrings and lists the 47 functions whose code actually changed. Each one was read and grouped in `data/triage.json` (`ast_body_review`).
5. [data/triage.json](data/triage.json) maps every BREAKING row to a page section, or to a written reason why it is not a real break.
6. The snippets ([snippets/](snippets/)) and their expected outcomes ([snippets/expectations.json](snippets/expectations.json)) were committed before the first run (commit `8cc2ba4`). [scripts/run_snippets.py](scripts/run_snippets.py) deploys [contracts/migration_probe.py](contracts/migration_probe.py) on Studionet for each version, makes two writes and runs all 20 snippets. Results, tx hashes and error messages are in [data/runs/](data/runs/).
7. [scripts/build_guide.py](scripts/build_guide.py) builds the page from the snippet files and the recorded runs, so the code and errors on the page are exactly what ran.
8. [scripts/docs_audit.py](scripts/docs_audit.py) checks every genlayer-py usage in `genlayer-docs` @ `264e880` against each version's API.
9. [scripts/check.py](scripts/check.py) re-proves P1–P7 from the recorded files, confirms the page is an exact rebuild, checks the MANIFEST and runs six negative controls.

## Reproduce

```bash
pip download genlayer-py==0.19.2 genlayer-py==0.20.0rc1 --no-deps -d wheels
python3 -m venv v19 && v19/bin/pip install wheels/genlayer_py-0.19.2-py3-none-any.whl
python3 -m venv v20 && v20/bin/pip install wheels/genlayer_py-0.20.0rc1-py3-none-any.whl
v19/bin/python -I scripts/api_snapshot.py data/api_0.19.2.json
v20/bin/python -I scripts/api_snapshot.py data/api_0.20.0rc1.json
python3 -I scripts/api_diff.py data/api_0.19.2.json data/api_0.20.0rc1.json data/api_diff.json API_DIFF.md
v19/bin/python -I scripts/run_snippets.py 0.19.2 data/runs/0.19.2.json        # needs Studionet
v20/bin/python -I scripts/run_snippets.py 0.20.0rc1 data/runs/0.20.0rc1.json
python3 -I scripts/build_guide.py
python3 -I scripts/check.py --wheels wheels --docs <genlayer-docs checkout at 264e880>
```

`run_snippets.py` creates a throwaway Studionet test key in `~/.config/glkit/keys.json` (or `$GLKIT_KEYS`) the first time it runs. The key is never printed or stored in this folder.

## Files

| Path | What it is |
|:--|:--|
| [GUIDE.md](GUIDE.md) | The migration guide as plain Markdown |
| [upstream/](upstream/) | Ready-to-PR files for `genlayer-docs`: the new page, the `_meta.json` entry, the fixed install note, [genlayer-docs.patch](upstream/genlayer-docs.patch) and [PR.md](upstream/PR.md) (title and body) |
| [API_DIFF.md](API_DIFF.md), [API_DIFF_rc1_to_main.md](API_DIFF_rc1_to_main.md) | Machine-generated public-API diffs |
| `data/api_*.json` | API snapshots: 0.19.2, 0.20.0rc1 and `main` @ `38dc2be` |
| `data/api_diff*.json`, [data/triage.json](data/triage.json) | Classified diffs and the row-by-row triage |
| `data/probe_*.json`, [data/ast_body_diff.json](data/ast_body_diff.json) | Behaviour probe and changed-function list |
| [data/runs/](data/runs/) | Studionet runs per version: tx hashes, receipts, snippet outcomes. `first-run/` holds the first run, made before five snippet pairs (b05 to b08, n10) were reshaped for display; every outcome was the same. |
| [data/docs_audit.json](data/docs_audit.json), [data/docs_build.txt](data/docs_build.txt) | Existing-docs audit and the docs build log |
| [PREREG.md](PREREG.md) | Checks and pass criteria, committed before the diff (commit `7786ef3`) |
| [MANIFEST.sha256](MANIFEST.sha256) | SHA-256 of every file in this folder |

## Limitations

- **0.20.0rc1 is a release candidate, and it is already out of date.** `main` has two more breaking changes (items 9 and 10). The final 0.20.0 may add or reverse changes. The scripts re-run against any new version: snapshot, diff, run, build, check.
- `inspect` sees names and signatures. Behaviour changes are only found where the probe or a snippet exercises them, or where the changed-function list was read by hand. A behaviour change inside a function that only changed in its annotations would be missed. The AST-body diff makes that unlikely but cannot rule it out.
- The TYPING class (579 annotation-only rows) is not counted as breaking. Projects that run a type checker in CI may still see new type errors, for example where `read_contract` now has a declared return type.
- The live runs use Studionet (chain 61999) only. Testnet presets were checked offline (addresses and IDs compared), not with transactions.
- Items 7 and 8 change which exception is raised for misuse or a malformed reply. Item 8 was shown with a stubbed RPC reply, because Studionet does not send malformed replies on request.
- The docs audit checks imports, method names, keyword arguments and documented signatures statically. It does not execute the docs' snippets, most of which need a deployed contract.
- The docs build was run once, in this environment (Node 22, Next.js 15.0.7). The patch targets `264e880`; later docs commits may conflict.
