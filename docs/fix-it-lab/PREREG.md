# Pre-registration: "Fix-it lab: 12 broken Intelligent Contracts"

Written and committed before any exercise contract, test, hint, grader or `verify.py` existed.
Anything changed after this commit is listed in `PREREG_AMENDMENTS.md`, with the reason.

Pinned versions: genlayer-test 0.29.2 (Direct Mode), runner `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`
(std library byte-identical to genvm tag `v0.2.16`, commit `387e1a66`, as shown in
`docs/solidity-to-genlayer`), genlayer-docs `a171ba9`, genlayer-studio `41c7366`, Python 3.13.

## 1. What the lab is

A self-paced lab for new builders. Each of 12 exercises is a small contract (or, for two
exercises, the small script around it) that looks right and fails. Each exercise has:

* the broken file the learner edits;
* a test that fails on the broken file and passes on a correct one;
* three hints of increasing detail (written after everything in sections 2 to 5 is frozen);
* a reference fix and a one-paragraph explanation that cites the docs line (or source line).

A one-file grader runs all 12 tests and prints which exercises are solved.

## 2. Why the lab needs its own GenVM rules on top of Direct Mode

The kit's `research/direct-mode-fidelity` study recorded (on studionet, same runner hash) that a
Direct Mode test does **not** apply several GenVM rules. Six of the 12 faults are exactly such
rules, so a plain Direct Mode test would pass on the broken contract. The lab therefore runs every
test in Direct Mode **plus a small rules layer** (`lab/genvm_rules.py`), each rule citing the line
of GenVM code or the studionet record that it copies. The rules are switched on by default and can
be switched off (`FIL_RULES=off`) to show what plain Direct Mode would miss.

| Rule | What it does in the lab | Copied from |
|---|---|---|
| R1 public | a call to a method without a `@gl.public` decorator is refused | genvm `v0.2.16` `_genlayer_runner.py:87-89`; studionet DISP01 |
| R2 payable | a call with value to a method without `.payable` is refused | `_genlayer_runner.py:92-93`; studionet DISP02 |
| R3 view | a `@gl.public.view` call's storage writes are thrown away after the call | studio `41c7366` `backend/node/genvm/base.py:636-637`; studionet DISP03 |
| R4 return | a return value is encoded as calldata and decoded again; one that cannot be encoded fails | studionet FLT01, RET02, RET03, RET05 |
| R5 nondet | a web request or LLM prompt outside a non-deterministic block fails | studionet NDW04, NDL03 |
| R6 json | an LLM reply is parsed as JSON only when `response_format="json"` was asked for | genvm `v0.2.16` `genlayer/gl/nondet/__init__.py:101`; studionet NDL01, NDL02 |

Two further pieces of lab machinery, for faults that only appear when more than one node runs:

* **Validators (faults 5, 6).** After the leader's call, the test swaps the model's reply for a
  second wording and runs the captured validator with Direct Mode's own `run_validator()`. This
  stands in for a validator whose model words its answer differently.
* **Message fee budget (fault 11).** A small local client with the two genlayer-py estimator
  names (`estimate_transaction_fees()` and `estimate_transaction_fees_for_write(...)`). The
  plain estimate has no message allocations; the write estimate runs the write in Direct Mode and
  allocates one message budget per message the write emitted. Sending a write whose emitted
  messages exceed its message allocations returns `CANCELED`. This copies what studionet did
  with the docs' own snippets B10 and B13 (kit `docs/docs-contracts-deployed`, txs
  `0xbd159119…` and `0x22a31ee0…`, both cancelled; the fee probe in that folder shows 0 allocations
  in the plain estimate and 1 in the write estimate).

## 3. The 12 faults (frozen)

| # | Folder | Fault | The broken code | Test | Reference fix | Cited source |
|---|---|---|---|---|---|---|
| 1 | `01-list-in-storage` | `list` in storage | guestbook field `entries: list[str]` | deploy, sign twice, count is 2 | `DynArray[str]` | docs `storage.mdx:34`, `:48` |
| 2 | `02-bare-generic` | bare `TreeMap` | scoreboard field `scores: TreeMap` | deploy, add points twice, read 7 | `TreeMap[str, u32]` | docs `storage.mdx:39`, `:51` |
| 3 | `03-sized-int-not-checked` | `u8(x)` trusted as a range check outside storage | `rate(stars)` does `s = u8(stars)` expecting a bad value to fail | `rate(5)`, then `rate(-3)` must be refused and the total stay 5 | explicit `1 <= stars <= 5` check with `gl.vm.UserError` | docs `types/primitive.mdx:11` |
| 4 | `04-web-outside-nondet` | web call outside a non-deterministic block | `refresh()` calls `gl.nondet.web.get` directly | `refresh()` stores the price from the mocked page | fetch inside a function passed to `gl.eq_principle.strict_eq` | docs `features/non-determinism.mdx:25`; `features/web-access.mdx:7` |
| 5 | `05-strict-eq-free-text` | `strict_eq` on free text | `strict_eq` over a free-text sentiment answer | leader reply, then a validator whose model words it differently must agree | ask for exactly one word, normalise it, then `strict_eq` | docs `equivalence-principle.mdx:16-19` |
| 6 | `06-json-without-asking` | model output parsed as JSON without asking for JSON | `json.loads(gl.nondet.exec_prompt(prompt))` | the model wraps JSON in a code fence unless JSON was asked for; `check()` must store the verdict | `exec_prompt(prompt, response_format="json")` | docs `crafting-prompts.mdx:36` |
| 7 | `07-view-that-writes` | a view method that writes storage | `@gl.public.view def next_ticket` increments a counter | two calls return 1 then 2 | `@gl.public.write` | docs `first-contract.mdx:34` |
| 8 | `08-missing-public-write` | missing `@gl.public.write` | `pause()` has no decorator | `pause()` then `is_paused()` is true | add `@gl.public.write` | docs `first-contract.mdx:34`; genvm `_genlayer_runner.py:88-89` |
| 9 | `09-return-not-encodable` | return type not calldata-encodable | `voters()` returns a `set` | `voters()` returns `["ada", "bob"]` | `return sorted(...)` | docs `examples/snippets.mdx:201` |
| 10 | `10-value-to-non-payable` | value sent to a non-payable method | `tip()` is `@gl.public.write` | `tip()` with value 1000, total is 1000 | `@gl.public.write.payable` | docs `features/value-transfers.mdx:16`, `:25` |
| 11 | `11-message-without-fee-budget` | message sent with no fee budget | `send_plan.py` prices a message-emitting write with the plain estimate | the write is `ACCEPTED` and the message reaches the target | `estimate_transaction_fees_for_write(...)` | docs `decentralized-applications/writing-data.mdx:28`; `features/messages.mdx` (193 lines) never says "fee" or "budget"; kit `docs/docs-contracts-deployed/README.md:52-53` |
| 12 | `12-clock-does-not-move` | `datetime.now()` expected to move inside a test | `clock.py` advances time with `time.sleep()` | claim, advance 3 s, claim again must succeed | `vm.warp()` to the later time | gltest 0.29.2 `direct/vm.py:164`, `:240-242`; kit `research/direct-mode-fidelity/README.md:58`; docs `features/transaction-context.mdx:57` |

In exercises 11 and 12 the learner edits the script around the contract (`send_plan.py`,
`clock.py`), because that is where the mistake is; the contract itself is correct.

## 4. Predictions (frozen)

P1. Under the lab rules, every broken exercise fails its test and every reference fix passes it (24 outcomes).

P2. The grader prints `0/12 solved` on the untouched lab and `12/12 solved` with `--solutions`.

P3. With the rules switched off (plain Direct Mode), the **broken** file **passes** its test in
faults 4, 7, 8, 9, 10 and 11 (Direct Mode misses them) and **fails** in faults 1, 2, 3, 5, 6 and 12.

P4. With the rules switched off, every reference fix still passes, except fault 6, whose fix fails
because the Direct Mode mock ignores `response_format` (it returns the fenced text unparsed).

P5. Every citation in the lab matches its pinned line, word for word.

## 5. Negative controls

* NC1: P2 (0/12 untouched, 12/12 solutions).
* NC2: P1, both directions, for all 12.
* NC3: two control contracts that are already correct (a counter with `@gl.public.write` and a
  payable deposit) give the same result with the rules on and off: the rules do not break correct code.
* NC4: each rule R1 to R6 is shown to fire on a one-line probe and not to fire on its correct twin.
* NC5: `verify.py` re-runs everything from a clean `git archive` copy.

## 6. Studionet

The rules layer and the kit's existing studionet records cover the GenVM side of every fault.
Faults 4, 5, 6 and 11 only appear under consensus, and each already has a recorded studionet run
in the kit (fault 4: NDW04 `0x4b6bc61e…`, NDL03 `0xcd187a4a…`; fault 5: docs snippets B02
`0x9c393874…` and B06 `0x0fbbf06b…`, both no consensus on `strict_eq` over page text, and NDV01
`0x0b6d78f4…`; fault 6: NDL02 `0x2cfc20ea…`, a JSON-looking reply comes back as `str`; fault 11:
B10 `0xbd159119…`, B13 `0x22a31ee0…`, cancelled with no message budget).

A fresh run of the lab's own contracts is planned only if studionet is free for this work, with a
hard cap of **10 transactions**, in this order, stopping at the cap: fault 5 broken (deploy, call),
fault 5 fix (deploy, call), fault 6 broken (deploy, call), fault 6 fix (deploy, call), fault 4
broken (deploy, call). Predicted: 5 broken no agreement, 5 fix agreement, 6 broken error,
6 fix success, 4 broken error. If studionet is not free, these exercises are marked
"shown locally only" with the reason, and the kit records above are the studionet reference.
Where a fresh run disagrees with Direct Mode plus the rules, the lab says so and uses the
studionet behaviour as the reference. Saved network records are stripped of validator
`node_config` blocks.

## 7. Order of work

1. This file, committed and pushed (its sha256 is recorded in the next commit message).
2. Broken contracts, tests, reference fixes and the rules layer, committed as frozen before any hint.
3. Hints, explanations, README, workshop guide, grader, controls, `verify.py`, `MANIFEST.sha256`.
