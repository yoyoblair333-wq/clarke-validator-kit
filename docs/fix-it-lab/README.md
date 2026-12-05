# Fix-it lab: 12 broken Intelligent Contracts

**Twelve small GenLayer contracts that look right and do not work.** Each one comes with a test
that fails, three hints that get more specific, and a reference fix with a short explanation and
the docs line behind it. You fix the code, run the grader, and see the exercise turn to "solved".
Everything runs on your own computer in about a second per exercise. No wallet, no network, no
tokens.

The mistakes are everyday correctness mistakes that new builders really make (a `list` in
storage, a view that writes, a missing decorator, `strict_eq` on free text, a message sent without
a fee budget, and so on). They are not security bugs.

Checked: on the untouched lab the grader prints **0/12 solved**; on the reference fixes it prints
**12/12 solved**. `python3 -I verify.py` re-checks that, plus every citation and every hash
(see [Verify](#verify)).

## Set up (5 minutes)

You need Python 3.12 or newer, `curl` and `sha256sum`.

```bash
cd docs/fix-it-lab
bash setup_env.sh
~/.cache/fix-it-lab/venv/bin/python grade.py
```

`setup_env.sh` makes a virtual environment with genlayer-test 0.29.2 in
`~/.cache/fix-it-lab/venv` and, if it is not there yet, downloads the GenVM v0.2.16 release (about
217 MB, checked against its sha256) into `~/.cache/gltest-direct/`. That release holds the runner
the contracts pin (`py-genlayer:1jb45aa8…`); the lab always uses it, even if a newer release is
also cached. After that everything works offline. You should see twelve lines marked `not yet`
and `0/12 solved`. Below, `python` means `~/.cache/fix-it-lab/venv/bin/python`.

## How to work an exercise

1. Open `exercises/01-list-in-storage/HINTS.md` and read the task at the top.
2. Run `python grade.py 01`. You see the failing test and its error.
3. Edit the file the task names (usually `contract.py`). Do not edit `test_exercise.py`.
4. Run `python grade.py 01` again until it says `1/1 solved`.
5. Stuck? Open Hint 1, then Hint 2, then Hint 3. Still stuck? `solution/` has the fix and an
   explanation with the docs line.

`python grade.py` with no number grades all twelve.

## The exercises

| # | What should happen | What goes wrong | Docs |
|---|---|---|---|
| 01 | A guestbook keeps every message | It will not even deploy | `storage.mdx:34` |
| 02 | A scoreboard adds up points | Deploying fails with the error `'K'` | `storage.mdx:39` |
| 03 | Ratings of 1 to 5 stars only | `-3` stars is accepted | `types/primitive.mdx:11` |
| 04 | A price feed reads a price from the web | The web call is refused | `features/non-determinism.mdx:25` |
| 05 | Two nodes agree on a review's sentiment | They never agree | `equivalence-principle.mdx:16-19` |
| 06 | A moderator stores the model's JSON verdict | `JSONDecodeError` on the first character | `crafting-prompts.mdx:36` |
| 07 | A ticket machine hands out 1, 2, 3… | Every ticket is number 1 | `first-contract.mdx:34` |
| 08 | The owner pauses the shop | "call to private method" | `first-contract.mdx:34` |
| 09 | A poll lists who voted | The answer cannot be sent back | `examples/snippets.mdx:201` |
| 10 | A tip jar accepts GEN | The tip is refused | `features/value-transfers.mdx:16` |
| 11 | One contract pings another | The transaction is `CANCELED` | `decentralized-applications/writing-data.mdx:28` |
| 12 | A faucet allows a second claim after its cooldown | The cooldown never ends in the test | `features/transaction-context.mdx:57` |

Docs paths are in genlayer-docs `a171ba9`, under `pages/developers/intelligent-contracts/` unless
they start with `decentralized-applications/`. In 11 and 12 the contract is correct and the
mistake is in the small script around it (`send_plan.py`, `clock.py`).

## Why the lab adds six rules to Direct Mode

The tests run in genlayer-test's **Direct Mode**, which runs your contract as ordinary Python.
That is fast, but it skips some checks the real GenLayer VM (GenVM) makes. Half of these
exercises are exactly such checks, so a plain Direct Mode test would call the broken contract
"fine". The kit's own study of this ([`research/direct-mode-fidelity`](../../research/direct-mode-fidelity/))
ran the same contracts on studionet and in Direct Mode and recorded each difference.

So the lab adds six small rules ([`lab/genvm_rules.py`](lab/genvm_rules.py)), each copied from the
GenVM code or from a recorded studionet run:

| Rule | On GenLayer | In plain Direct Mode | Exercises |
|---|---|---|---|
| R1 public | a method without `@gl.public.*` cannot be called | callable | 08 |
| R2 payable | value sent to a non-payable method is refused | accepted | 10 |
| R3 view | a view's storage writes are thrown away | kept | 07 |
| R4 return | a return value must be encodable as calldata | anything goes | 09 |
| R5 nondet | web and LLM calls only inside a non-deterministic block | allowed anywhere | 04 |
| R6 json | a model reply is a dict only with `response_format="json"` | JSON-looking text becomes a dict | 06 |

Try `python grade.py --rules off`: the untouched lab then shows **6/12 solved** (exercises 04,
07, 08, 09, 10 and 11 pass while still broken), and the reference fix for 06 fails, because the
Direct Mode mock ignores `response_format`. That is the lesson behind the lab: **a passing Direct
Mode test does not mean the contract works on GenLayer.** The controls in
[`controls/`](controls/) show that the rules leave correct code alone.

Two exercises need more than one node, which Direct Mode does not have:

* **05** plays a validator: after the leader's call the test gives the model a second wording
  and re-runs the function, as `strict_eq`'s validator does.
* **11** uses a small local client ([`lab/fees.py`](lab/fees.py)) with genlayer-py's two fee
  estimators. A write that emits more messages than its fees budget for comes back `CANCELED`,
  as studionet did with two of the docs' own snippets.

## Studionet

Every fault that only appears on the network (04, 05, 06 and 11, plus 07 to 10) already has a
recorded studionet run in this kit, and each explanation names its transaction:

| # | Studionet record | Result |
|---|---|---|
| 04 | NDW04 [`0x4b6bc61e…`](https://explorer-studio.genlayer.com/tx/0x4b6bc61e069d324cd798ab2c0fb0a3633968b9e55f3c3ad38873a9a7cf6b28c9), NDL03 [`0xcd187a4a…`](https://explorer-studio.genlayer.com/tx/0xcd187a4aaebc4d410d0a240da79e0cda7ba7e99d0e8a3db993b5a30253e0c3a2) | web call and prompt outside a nondet block fail |
| 05 | docs snippets B02 [`0x9c393874…`](https://explorer-studio.genlayer.com/tx/0x9c3938747fab3df8e287b775347ccdc8a8ce37d6d9626477c54fab2205b3fec1), B06 [`0x0fbbf06b…`](https://explorer-studio.genlayer.com/tx/0x0fbbf06b9395b4cd1b615c3ea82be9b2894566703908c69076fbcf2e73130736) | `strict_eq` over page text: no consensus |
| 06 | NDL02 [`0x2cfc20ea…`](https://explorer-studio.genlayer.com/tx/0x2cfc20ea3016c8596f8962c3a839ed214321247a68317f2def78634ba15f87f3) | a JSON-looking reply arrives as `str` |
| 07 | DISP03 (deploy [`0x5835923c…`](https://explorer-studio.genlayer.com/tx/0x5835923c8ea27b486c4bc9a6201b6f1293f1c28534cd959f35479def341a40ab)) | a view's write is not kept |
| 08 | DISP01 [`0x49b16744…`](https://explorer-studio.genlayer.com/tx/0x49b167448616f063989f04a3066a06b48236c732dbeaebd91a53bf6a54f60452) | call to an undecorated method refused |
| 09 | RET03 [`0xc1c0a47e…`](https://explorer-studio.genlayer.com/tx/0xc1c0a47e81e4210cca9d7d7e7b10b278ade30ff6e45b4a52a2d6ab59e23e70e9) | returning a set fails |
| 10 | DISP02 [`0x1ad8c6a0…`](https://explorer-studio.genlayer.com/tx/0x1ad8c6a051b5598945143e0d8d0afb29ca2d36ac02c64cbd36c471021d1353f4) | value to a non-payable method refused |
| 11 | docs snippets B10 [`0xbd159119…`](https://explorer-studio.genlayer.com/tx/0xbd1591198d54abc83e52e129a70d379c01301e4873d27735852b8848be2f01e3), B13 [`0x22a31ee0…`](https://explorer-studio.genlayer.com/tx/0x22a31ee026884b1fa5c47b3636aa619f80a64b3a3490d9d9266dd4edaf088fb3) | message-emitting write with no message budget: `CANCELED` |

NDW04 to RET03 are in [`research/direct-mode-fidelity/results/matrix.json`](../../research/direct-mode-fidelity/results/matrix.json);
B02 to B13 are in [`docs/docs-contracts-deployed/results/results.json`](../docs-contracts-deployed/results/results.json).

**The lab's own contracts were not run on studionet** (shown locally only). The pre-registration
allowed up to 10 fresh transactions for exercises 04, 05 and 06, but the network was in use by
another study while this lab was built, so the kit's records above are the studionet reference.
They use the same runner hash (`py-genlayer:1jb45aa8…`) as the lab.

## Run it at a workshop

See [`WORKSHOP.md`](WORKSHOP.md): a 90-minute plan, how to set up a room, and which exercises to
pair.

## How it was built

* [`PREREG.md`](PREREG.md) froze the 12 faults, the six rules, the predictions and the controls
  before any exercise existed (commit `498e4d66`, sha256 `bbbc1e0c…29de`). The exercises, tests and
  fixes were then committed as frozen (`88bbdb5b`) before any hint was written.
  [`PREREG_AMENDMENTS.md`](PREREG_AMENDMENTS.md) lists the two changes made while building, with
  their reasons (how the validator is run in 05; why 11's message recipient is an address only).
* All five predictions held: P1 (12 broken fail, 12 fixes pass), P2 (0/12 and 12/12), P3 (plain
  Direct Mode misses exactly 04, 07, 08, 09, 10, 11), P4 (with the rules off only fix 06 fails),
  P5 (every citation matches its pinned line).

## Verify

```bash
cd docs/fix-it-lab
bash setup_env.sh
python3 -I verify.py
```

`verify.py` needs only the standard library. It runs the tests with `FIL_PY` if set, otherwise
with `~/.cache/fix-it-lab/venv/bin/python` (made by `setup_env.sh`). Without that toolchain, the
eight checks that run tests are reported as SKIP with the reason; they never count as passed.

With the toolchain, in a git checkout: **21/21 checks pass, 1 skipped** (the line count of the
docs' messages page needs a genlayer-docs clone). Set `FIL_DOCS_REPO`, `FIL_GENVM_REPO` and
`FIL_STUDIO_REPO` to clones of genlayer-docs, genvm and genlayer-studio and it is **22/22**; the
cited upstream lines are then re-read from source instead of checked by their stored hash. In a
`git archive` copy the history checks are skipped (one SKIP line).

It checks the pre-registration hash and history, the manifest, the four grader runs against the
saved results in `data/`, the controls with the rules on and off, every citation against its
pinned line, that every studionet transaction named here is in a saved record, and the folder's
wording.

Pinned versions: genlayer-test 0.29.2; runner `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`
(std library = genvm `v0.2.16`, `387e1a66`); genlayer-docs `a171ba9`; genlayer-studio `41c7366`.

## Files

| Path | What |
|---|---|
| `exercises/NN-*/` | the file to fix, `test_exercise.py`, `HINTS.md`, and `solution/` with the fix and `EXPLANATION.md` |
| `grade.py` | the grader |
| `lab/genvm_rules.py`, `lab/fees.py`, `conftest.py` | the rules layer, the fee client, the test fixtures |
| `controls/` | negative controls: a correct contract, and a probe for each rule |
| `citations.json`, `tools/pin_citations.py` | every cited line with its exact text, and the script that pinned them |
| `data/` | saved grader results for the four modes |
| `setup_env.sh` | makes the toolchain (genlayer-test 0.29.2, GenVM v0.2.16) |
| `verify.py`, `MANIFEST.sha256` | re-checks everything; hashes of every file |
