# Why one in four leader executions "fails" on Studionet: a root-cause taxonomy, and the docs page builders need

**In plain English:** about one in four Studionet transactions ends with the leader's execution marked `ERROR`
(154 of 582 sampled executions, 26.5%). We classified every one of them by a rule set written down before we looked.
**Almost none of them are crashes.** 145 of 154 (94.2%, 95% CI 89.3–96.9%) are contracts refusing input on
purpose with `gl.vm.UserError`, for example `[EXPECTED] COURT_ACTION_NOT_FOUND`. Real contract bugs and packaging
mistakes are 7 of 154 (4.5%, 2.2–9.1%). Model, web-provider and timeout failures are 0 of 154 (0–2.4%). Two (1.3%)
could not be classified and were not guessed. So "a quarter of executions fail" mostly means "a quarter of calls
were refused by the contract", and Studio's own `error_code` field was empty on all 154. We wrote the missing
"Why did my transaction fail?" docs page (a patch for genlayer-docs), and confirmed a minimal reproducer and a fixed
twin live for each of the 7 failure classes it teaches.

Independently verified: the sampling frame, both classifiers, the hypotheses and the controls were committed before
any sampled transaction was read (`PREREG.md`, commit `9d8d213`), and `python3 -I verify.py` re-derives every number
on this page from the raw receipts, offline, with the standard library only.

Date: 5 December 2026. Network: GenLayer Studionet (`https://studio.genlayer.com/api`, chain id 61999). Sample: 650
transactions drawn uniformly from the 47,638 created between 2026-11-21 and 2026-12-04 UTC, read 15:45–16:28 UTC.
Pinned sources: genlayer-studio `v0.123.6` (`41c7366`), genvm `abb71bf`, genlayer-docs `264e880`. Author: 3books /
ForeignRiches Capital, Clarke validator operator. Nothing was filed upstream and nothing was submitted to the Portal.

## Results

### The taxonomy (unit: transactions whose deciding leader receipt is `ERROR`, n = 154)

| Group | Fine class | Count | Share | 95% CI (Wilson) | Sender-weighted share |
|:--|:--|--:|--:|:--|--:|
| INTENDED | DELIBERATE_REVERT (`gl.vm.UserError`) | 145 | 94.2% | 89.3–96.9% | 83.9% |
| CONTRACT | UNCAUGHT_EXCEPTION (`AttributeError`, `TypeError`, `RuntimeError`, `Exception`, 1 each) | 4 | 2.6% | 1.0–6.5% | 7.1% |
| CONTRACT | INVALID_PACKAGE (`invalid_contract`, `invalid_contract runner malformed`) | 2 | 1.3% | 0.4–4.6% | 3.6% |
| CONTRACT | RESOURCE_LIMIT (`out_of receipt nondet_output`) | 1 | 0.6% | 0.1–3.6% | 1.8% |
| UNCLASSIFIABLE | see finding 6 | 2 | 1.3% | 0.4–4.6% | 3.6% |
| CALLER, SENDER_FEES | (calldata mismatch, fee refusal) | 0 | 0% | 0–2.4% | 0% |
| EXTERNAL, TIMEOUT | (model/web provider, internal, timeout) | 0 | 0% | 0–2.4% | 0% |

Sender-weighted: each of the 56 senders with at least one leader error counts once, split over its errors.
Other counts: 650 drawn; 68 had no leader execution (67 plain type-0 transfers, 1 type-3), leaving 582 executions;
error rate 154/582 = 26.5% (23.0–30.2%), 30.1% for contract calls (151/502) and 3.8% for deployments (3/80);
168 of 639 consensus rounds had a leader error (rotations repeat a leader's error).

### Pre-registered hypotheses

| # | Statement | Result | Verdict |
|:--|:--|:--|:--|
| H1 | Most leader errors are builder-preventable (CALLER + CONTRACT + SENDER_FEES; lower bound > 50%) | 7/154 = 4.5% (2.2–9.1%) | **rejected** |
| H1s | Builder-preventable + deliberate refusals ≥ 80% (lower bound ≥ 70%) | 152/154 = 98.7% (95.4–99.6%) | **supported** |
| H2 | ≤ 4 classes cover 80% of errors | 1 class (DELIBERATE_REVERT) | supported |
| H3 | Studio's `error_code` empty on ≥ 90% of leader errors; `CONTRACT_ERROR` never seen | empty on 154/154; `CONTRACT_ERROR` 0 | supported |
| H4 | Error rate within 15–40% (`studio-validators` reported 26%) | 26.5% | supported (replicates) |
| H5 | H1's verdict holds when each sender is weighted equally | sender-weighted builder share 12.5% | supported (same verdict) |

The pre-registered expectation was that most errors would be crashes a builder could prevent (expected
DELIBERATE_REVERT share 35%). That was wrong: the main hypothesis is rejected, in favour of a simpler story.

### Agreement and controls

| Check | Result |
|:--|:--|
| Second, independently built automatic classifier (keyword scoring plus Studio's own heuristic), Cohen's κ on groups | **0.94** (153/154 agree; κ on fine classes 0.88). Accepted (threshold 0.70). No human second rater was available; this is the named substitute. |
| NC1: 20 known-successful kit transactions re-read live | 20/20 NO_ERROR under both classifiers |
| NC2: 75 designed failures and 374 successes from two other kit studies (development set, disclosed in PREREG) | 75/75 and 374/374 |
| NC3: reproducer shows its class, fixed twin is NO_ERROR (live) | 7/7 pairs (table below) |
| NC4: synthetic records (empty traceback, no receipt, nested parse failure) | 3/3 |
| `verify.py` | 60/60 checks pass (`python3 -I verify.py`), including 3 negative controls that corrupt a copy of the data |

## What was found

1. **The 26% is real, and it is mostly contracts saying no.** The rate replicates `studio-validators` (26%, a
   different sample and API, June–December) at 26.5%. 94% of those errors are `UserError` refusals written by the
   contract's author: "members only", "payout already delivered", "[EXPECTED] ROUND_NOT_OPEN". Consensus then agrees
   on the refusal and the transaction is `ACCEPTED`/`FINALIZED` with an error outcome. Anyone reading "failed
   executions" as a health metric for Studionet should count these separately from crashes.
2. **A few senders dominate.** One sender produced 62 of the 154 errors (40%), all the same message:
   `[EXTERNAL] no valid major prices for AUD/USD`. The top three senders produced 99 (64%). Weighting every sender
   equally changes the shares (refusals 84%, crashes 12.5%) but not any verdict.
3. **Post hoc, not pre-registered: what the refusals say.** Of the 145 refusals, 62 start `[EXTERNAL]` (1 sender),
   51 `[EXPECTED]` (15 senders), 1 `[LLM_ERROR]`, 0 `[TRANSIENT]`, and 31 have no prefix (30 senders). So by count
   43% of all refusals are a contract reporting that an outside data source failed. That is an infrastructure-like
   failure the contract chose to record as a `UserError`, and it is invisible to Studio's error codes. The prefix
   convention is spreading (16 senders use it), which makes it worth defining once (finding 7).
4. **Real crashes are rare and varied.** 4 uncaught exceptions (a storage write of a `str` into a typed slot,
   an `int` passed where `exec_prompt` expects an image, a plain `RuntimeError`, an `Exception` with an error code),
   2 deployments GenVM refused as packages, 1 receipt-size limit. No calldata mismatches, fee refusals, model-provider
   failures, web failures or timeouts appeared in the deciding leader receipt of any sampled transaction. Studio
   replaces a leader whose model provider fails fatally (`consensus/base.py:3163-3176`), so such failures are not
   expected to show in the final receipt; this study does not measure them.
5. **Studio's error codes do not describe contract failures.** `genvm_result.error_code` was empty on 154 of 154
   leader errors. Of the 11 `GenVMErrorCode` values (`backend/node/genvm/error_codes.py:69-87`), `CONTRACT_ERROR` is
   defined but never assigned anywhere in `v0.123.6`. For plain-text VM errors Studio derives the code by searching
   the message **and the contract's stderr** for words such as `429`, `timeout` and `authentication`
   (`error_codes.py:328-348`, called at `genvm/base.py:584`), so a contract traceback that happens to contain `429`
   would be labelled `LLM_RATE_LIMITED`. This did not occur in the sample; it is a code reading. None of the 11 codes
   is mentioned in genlayer-docs `264e880` (`pages/developers/error-reference.mdx` covers chain revert selectors).
6. **Two results fall outside the pinned vocabulary, and were not guessed.** One leader result is the VM message
   `OOM fees internal`, which is not among the error strings of `v0.123.6` (`public_abi.py:50-389`); one leader
   result is plain text, `Contract 0x… not found`, with no result-kind byte. Both suggest Studionet runs code newer
   than the pinned tag in places. Every other behaviour seen matched `v0.123.6`. No response carried a version header
   (`server: cloudflare` only).
7. **The docs define the error prefixes twice, inconsistently, and their example produces a crash.**
   `crafting-prompts.mdx:205-206` calls `[EXTERNAL]` "non-deterministic"; `equivalence-principle.mdx:439` calls it
   "deterministic". The crafting-prompts example raises the prefixed message as a `ValueError`, which GenVM records
   as the VM error `exit_code 1` (the UNCAUGHT_EXCEPTION reproducer below shows this), so the prefix never reaches
   the transaction result. The docs patch fixes both.
8. **Leader-only mode is common among errors.** 63 of the 154 errors were leader-only transactions (one model, no
   validators), mostly from the top sender.

## Reproducers (live on Studionet)

Contract `contracts/reproducers.py`, deployed at `0x6F2C6dCcbEFEEbFb268fa3e14415a63Fc7476eEF`
(tx `0x20764951427685039a83c0550c4259f0ea005c41b476fc895a53a396653a9f03`). 15 transactions in all.
The pre-registered rule asked for a reproducer for every class with at least a 3% share; only DELIBERATE_REVERT
qualified. The other six are the docs page's worked examples, added after the sample was read (Deviations D2).

| Class | Reproducer → class seen | Fixed twin → NO_ERROR |
|:--|:--|:--|
| DELIBERATE_REVERT (pre-registered) | `deposit(0)` `0x3abceac9d2e5bb1c96a412603eb2b379e3de80f8f976ae791fa1cfc56d2cb12e` | `deposit(5)` `0xdf0809becb87ee514b967d2acc32e1678af2a8a393583380aaf537ef1a1ca1cd` |
| UNCAUGHT_EXCEPTION (`KeyError` on a missing `TreeMap` key) | `balance_of_bad("bob")` `0xb24b8a1c04c4116c4e885bd38bada82a5f0b9bf75bfb8b572f5afd884a67501f` | `.get(key, default)` `0x42b4d35a85a65a2d0a4401106594740f5032b41b6b5b6cae63fe75b3820d1ed5` |
| INVALID_PACKAGE (no runner header) | deploy `package_no_header.py` `0xa0580a666315a23278833d6852c873eff33d00e04e9aec09f8997d364df114ea` | deploy `package_fixed.py` `0x664ee698bf27ae756fe55ccccf7ba9096c264e558be945f4492486ce66760376` |
| NONDET_RULE (model call outside a block) | `ask_bad()` `0x47f086f0745638d1fc8028f38648aa77d7c75f5409e44be687a54d7bb0fbce23` | `ask_fixed()` `0xe11ce4ea741ba036dd1edc4bdb4674de20e9caca8640201abd63f87feb5fe873` |
| MODEL_OUTPUT_PARSE (`json.loads` on free text) | `parse_bad()` `0xcae1a50ab7dda4ed544d816347443ddc088456724e7fb6abb40a1d50697d8e04` | `parse_fixed()` `0xbbf0d3948ed9dc08ba58c3b99868999f55f9ad24df6e0ace932f3fcb8cd1344d` |
| RETURN_NOT_ENCODABLE (returns a `float`) | `ratio_bad()` `0x96113dcbb795a95c610a8bd7ee601fa2398ba5d0a018671f32bbe6d963f08a9c` | `ratio_fixed()` `0x247aeb072564eec774ab7da18412738ab0453691b0b09fff7660138b965bb641` |
| CALL_ARGS_MISMATCH (two arguments to a one-argument method) | `deposit(1, 2)` `0xf51e89256a89a187b06ca2d2f46b59b817b72093fe09a3e038ac1984bd9596e8` | `deposit(1)` `0xa4d84ff3f79801389c418a8a8167d98ab37b2867839d8ded6ba2d71de87ca969` |

One observation from the reproducers: a `JSONDecodeError` raised inside `gl.eq_principle.strict_eq` surfaced as a
top-level `exit_code 1`, not as the `vm error: …` user error the SDK source suggests; the docs page says so.

## The docs page

`docs_patch/why-did-my-transaction-fail.mdx` is a complete page; `docs_patch/genlayer-docs-264e880.patch` adds it
to the Developers section (`_meta.json`) and corrects the two prefix definitions and the `ValueError` example. The
patch applies cleanly to a fresh checkout of `264e880` (`git apply --check`). The page:

- shows where the error is stored and how to decode the result byte (`verify.py` runs that decoding on the seven
  reproducers' real receipts: 7/7);
- step 1, is it a deliberate refusal, with one table of the four prefixes and what a caller should do;
- step 2, every GenVM error string family with cause and fix;
- step 3, the common traceback endings with cause and fix;
- all 11 Studio error codes, including that `CONTRACT_ERROR` is not set and that the keyword heuristic can mislabel.

## Adoption

1. **genlayer-docs:** apply `docs_patch/genlayer-docs-264e880.patch` (one new page, three small edits).
2. **Studio explorer:** show a failed leader result in three states, not one: *refused by contract* (result kind 1),
   *crashed* (kind 2, with the last traceback line), *infrastructure* (Studio's LLM/web/timeout codes). Count
   them separately in any "failed" statistic.
3. **Studio backend:** set `error_code` for contract failures (for example `CONTRACT_ERROR` for `exit_code`,
   a new `USER_ERROR` for refusals), and run the keyword heuristic on the VM message only, not on the contract's
   stderr. `classify/primary.py` is a 216-line, standard-library reference for the mapping.
4. **Contract authors:** raise refusals with `gl.vm.UserError` and one of the four prefixes; return `[EXTERNAL]` or
   `[TRANSIENT]` when an outside source fails, so callers know to retry.
5. **Tooling (genlayer-js, genlayer-py, the CLI):** after a write is decided, decode the leader's result byte and
   print the refusal message or the last traceback line, instead of only the status.
6. **Counts for the Studio team (infrastructure classes only):** 0 of 154 deciding leader errors were LLM, web,
   internal or timeout failures (95% upper bound 2.4%); 1 `OOM fees internal` and 1 kind-less "not found" result.

## Method

- **Frame and draw** (PREREG section 2): Studio's explorer route `/api/explorer/transactions?page=i&limit=1` over a
  closed two-week window, N = 47,638 (unchanged across all 650 reads), simple random sample of 650 indices with a
  stated seed. The explorer route is served by the same Studio backend and returns full consensus data; Studio's RPC
  has no listing method.
- **Classification:** `classify/primary.py` (ordered rules mapped to Studio and GenVM source lines, PREREG section 3)
  and `classify/secondary.py` (independent keyword scoring). Both frozen; their SHA-256 are in `prereg.sha256` and
  re-checked by `verify.py`.
- **Statistics:** Wilson 95% intervals; sender-weighted shares; Cohen's κ.
- **Budget:** 691 logged reads (650 sample, 21 controls including one HTTP 502 retried after `Retry-After`, 15
  reproducer polls, 5 probes), at least 4 s apart; 15 transactions from a new test key role. The SDK's own calls to
  send those 15 transactions (one fee estimate, nonce and send calls) are not in `data/requests.jsonl`.
- **Kit senders:** 37 of the 650 sampled transactions came from this kit's own test keys; 1 of the 154 errors did.
  Excluding it changes nothing (builder-preventable 7/153). The flags were derived from the kit's test-key addresses,
  which are not published here.

## Deviations

- **D1 (before sampling, in PREREG):** two rules were adjusted against the development set; "stratified" sampling
  replaced by simple random sampling.
- **D2 (after the sample was read):** the post-hoc tables (refusal prefixes, not-executed types, leader-only counts,
  unclassifiable results) were added to `scripts/analyze.py` under `posthoc` and are labelled as such. Six
  reproducers below the 3% threshold were added as docs examples. No pre-registered rule, threshold or classifier
  changed.
- **D3 (during sampling):** an interim tally of the first 190 records was looked at to prepare the reproducer
  contract. Rules and thresholds were already frozen and were not changed.
- **D4 (after sampling):** `data/anchors.json` was reduced to labels only, so the cited studies' receipts are not
  duplicated here; `verify.py` rebuilds them with the frozen `scripts/anchors.py` and checks the label list matches.

## Limitations

- **The deciding leader receipt only.** Failures that make Studio replace the leader (fatal model-provider errors)
  never reach that receipt, so this study cannot say how often they happen. 168 of 639 rounds had a leader error;
  per-round causes are in the raw data but were not separately classified.
- **Two weeks, one network, few heavy users.** The top three senders produced 64% of errors. Sender weighting is
  shown, but a different fortnight could look different.
- **"Deliberate" is the author's choice, not proof of correct behaviour.** A refusal can hide a bug (a contract that
  refuses everything). The class says only that the author's own `UserError` fired.
- **Stored stderr is the last 6,000 characters.** No sampled stderr was longer than that, so nothing was cut.
- **The second classifier is automatic and written by the same team.** κ = 0.94 shows the rules are stable across two
  methods, not that a human expert would agree; the 75 designed failures are the closer check.
- **Studionet runs code newer than the pin in places** (finding 6); line numbers refer to `v0.123.6`.

## Reproduce

```bash
python3 -I verify.py                                  # everything, offline, standard library only
python3 -I scripts/anchors.py                         # rebuild the development set (then labels only, D4)
WLF_MIN_GAP_S=4 python3 -I scripts/sample.py frame    # live: frame size
WLF_MIN_GAP_S=4 python3 -I scripts/sample.py sample   # live: the 650 reads (resumable)
WLF_MIN_GAP_S=4 python3 -I scripts/sample.py controls # live: NC1
venv/bin/python -I scripts/repro.py                   # live: NC3 (genlayer-py 0.19.2; test key role "wlf-repro")
python3 -I scripts/analyze.py                         # labels.csv and results.json
python3 -I scripts/make_manifest.py
```

## Files

| Path | What |
|:--|:--|
| `PREREG.md`, `prereg.sha256` | the pre-registration and the hashes of the frozen code |
| `classify/` | the primary and second classifiers |
| `scripts/` | paced reader (`net.py`), sampler, anchors, analysis, reproducer runner, manifest |
| `contracts/` | the reproducer contract and the two package variants |
| `data/sample.jsonl` | the 650 reduced raw receipts (every transaction hash) |
| `data/labels.csv` | the labelled sample: hash, sender, both classifiers' labels, Studio code |
| `data/results.json` | every number on this page |
| `data/controls.jsonl`, `data/anchors.json`, `data/repro_run.json` | NC1, NC2 labels, NC3 |
| `data/frame.json`, `data/requests.jsonl`, `data/kit_sender_flags.json` | frame, request log, kit-sender flags |
| `docs_patch/` | the docs page and the patch for genlayer-docs `264e880` |
| `verify.py`, `MANIFEST.sha256` | the independent check and file hashes |

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
