# Consensus-verified research: GenLayer validators check this kit's own headline numbers

> **Note for reviewers.** This is a method demo and a small live measurement on studionet (chain 61999), not a claim that any study in this kit is right or wrong. Every check reads a file that is already public in this repository, at a pinned commit. No dollar values appear anywhere. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The problem: research reports quote numbers, and nobody re-checks them against the data. Here an Intelligent Contract has GenLayer validators fetch a study's data file and README themselves and agree on whether the data supports a quoted claim. Result: on the first run of 12 claims from 9 kit studies, consensus confirmed 9 of 10 true claims, rejected both deliberately false controls (one of which a plain "are the numbers in the file?" check would have passed), and left 1 true claim undetermined after 4 rounds of disagreement. Agreement was not stable on harder claims: re-running the three contested claims changed all three outcomes, including one true claim recorded as false; re-running three uncontested claims changed none.**

Date: December 4, 2026 (UTC), transactions 19:05 to 19:36. Network: studionet (`https://studio.genlayer.com/api`, chain 61999). Contract: [`contracts/claim_checker.py`](contracts/claim_checker.py), deployed at [`0x80DCd74cDa63c97A538bd980120EA6D07231DEC6`](https://explorer-studio.genlayer.com/address/0x80DCd74cDa63c97A538bd980120EA6D07231DEC6). CLI: [`cvr.py`](cvr.py). Independent verifier: [`verify.py`](verify.py). Data: [`data/`](data/). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) (54, offline). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

Every number below is re-derived from raw files by [`verify.py`](verify.py), which shares no code with the producer; its result is in the last column ([`data/verify_report.json`](data/verify_report.json), 80 of 80 checks PASS).

| What | Number | Source (file: field, line) | Verify |
|---|---:|---|---|
| Claims checked in the main run / studies they come from | **12 / 9** | [summary.json](data/summary.json): `claims_checked`, `studies` (lines 2-3) | PASS |
| True claims confirmed by consensus (`MAJORITY_AGREE`, `supported: true`) | **9 of 10** | summary.json: `true_claims`, `true_confirmed` (lines 4-5) | PASS |
| False controls rejected by consensus (`MAJORITY_AGREE`, `supported: false`) | **2 of 2** | summary.json: `false_controls`, `false_rejected` (lines 6-7) | PASS |
| ...of which a literal "all numbers appear in the data file" check would have passed | 1 (F02) | summary.json: `literal_check_would_pass_false_controls` (line 32) | PASS |
| Main-run transactions that reached `MAJORITY_AGREE` | 11 of 12 | summary.json: `majority_agree` (line 8) | PASS |
| Claim left undetermined after 4 rounds | 1 (C09) | summary.json: `not_determined` (line 35); [history.json](data/history.json) | PASS |
| Claims with at least one disagree or timeout vote in any round | 4 of 12 (C03, C06, C07, C09) | summary.json: `split_claims` (line 26) | PASS |
| Consensus rounds used by the 12 main claims (12 would mean no rotation) | 17 | summary.json: `rounds_main` (line 160) | PASS |
| Final-round seats: agree / disagree / timeout / idle (cancelled at quorum) | 34 / 6 / 1 / 19 of 60 | summary.json: `final_round_votes` (lines 9-14) | PASS |
| Leaders (every round of every check, 30 rounds) whose own verdict matched the truth | **29 of 30** | summary.json: `leader_verdicts_all_rounds` (line 161) | PASS |
| Rounds where the leader's own node, re-checking as a validator, rejected its own output | 6 of 30 | summary.json: `own_node_disagreed` (line 167) | PASS |
| Repeats of the 3 contested claims whose outcome changed | **3 of 3** | summary.json: `followups_and_repeats` (line 39) | PASS |
| Repeats of 3 uncontested claims whose outcome changed | 0 of 3 | same | PASS |
| Manifest roots anchored on chain and recomputed from git | 9 of 9 match | [data/manifests/](data/manifests/), live_run.json `anchor_*` steps | PASS |
| Transactions sent (deploy + 12 claims + 9 anchors + 7 follow-up/repeats) | 29 | summary.json: `transactions_sent` (line 38) | PASS |

"Truth" means the answer [`verify.py`](verify.py) computes in plain code from each data file (functions `gt_C01` to `gt_C10`), which agrees with the `expected` column of [`data/claims.json`](data/claims.json) for all 12 claims.

## In plain language

A study in this kit says, for example, "Bradbury had 4,945 five-validator rounds". The number comes from a data file in the same folder. Normally a reader trusts the author. Here a contract asks five GenLayer validators to check it instead. Each validator downloads the data file and the README from GitHub on its own, computes their SHA-256 fingerprints, and asks its own AI model one question: does this file support this sentence? The model answers yes or no and says which number it found. The validators must agree on the file fingerprints exactly and on the yes or no; if the answer is yes, the numbers they quote must overlap. The agreed answer is stored on chain with the file fingerprints, so anyone can later prove which bytes were judged.

To test that the check is not a rubber stamp, two claims were deliberately falsified: one with a changed digit (4,954 instead of 4,945) and one that keeps both real numbers but puts them in the wrong place ("1,465 of 1,465 replays reproduced" when the file says 1,451 of 1,465). A simple text search would pass the second one, because both numbers are in the file. The validators rejected both.

## How this differs from existing kit work

I checked `research/*`, `tools/*`, `integrations/*` and `contracts/*`. One overlap is real and stated first.

| Kit item | What it does | Overlap / difference |
|---|---|---|
| [integrations/glevidence](../../integrations/glevidence/) (`EvidenceCourt.judge`) | Validators capture one web page, hash it, and answer a YES/NO question about it by consensus | **Same mechanism class** (fetch + hash + LLM verdict under consensus). Different in: two sources per check (data file and README), a claim-specific structured verdict (`supported` plus the number found, with a number-overlap rule), an in-contract literal number check recorded next to the verdict, and study-level manifest anchoring. glevidence is a general evidence tool; this is the research-audit application of the idea, plus a measurement of how well it works |
| [contracts/release-attest](../../contracts/release-attest/) | Consensus-verified facts about node and GenVM releases (hashes, dates, quoted breaking changes) | Same "validators re-read public sources" idea, applied to software releases; nothing about research claims |
| [tools/ai-audit-trail](../../tools/ai-audit-trail/) | Turns an existing GenLayer transaction into a sealed decision record for compliance | Reads finished transactions; sends none. This study creates the decisions it later reads (`cvr.py history`) |
| [research/determinism-replay](../determinism-replay/) | Replays transactions to test that deterministic code reproduces | About contract execution; here the non-deterministic part (model verdicts) is what is measured, including the leader's own node rejecting its own output |
| [research/equivalence-benchmark](../equivalence-benchmark/), [research/verdict-cost](../verdict-cost/) | Which equivalence principle reaches consensus, and what a verdict costs | Generic tasks. Not reused here; this study adds one real-world custom principle and its live agreement data |
| All other studies | Each reports its own numbers | None of them checks another study's numbers. Nine of them are the subjects here |

What is new: a contract and CLI that turn a study's README claim plus its data file into an on-chain, hash-pinned verdict; per-study SHA-256 manifests anchored on chain; a live test with false controls; and the finding that agreement on such verdicts is not stable for claims that need arithmetic or carry a qualifier.

## 1. Method

**Claims.** `cvr.py extract` scans a study's README (the bold headline, "Key numbers" and TL;DR rows) for sentences whose numbers also appear in a small CSV or JSON file of that study, and returns up to 3 with the file and the matching lines ([`data/extracted_claims.json`](data/extracted_claims.json), 9 studies). From that output and the same README lines I wrote the 12 claim strings in [`data/claims.json`](data/claims.json), each with the README line it comes from and a note on how it was shortened. Three claims need arithmetic the file does not spell out: C02 (97.9%), C06 (898 = 3,066 - 2,168, and 29%), C08 (26%). C09 contains the word "every".

**False controls.** F01 is C01 with 4,945 changed to 4,954. F02 is C04 with 1,451 changed to 1,465, so both of its numbers still occur in the data file.

**Contract** ([`contracts/claim_checker.py`](contracts/claim_checker.py), GenVM v0.2.16 Python SDK, same runner header as the kit's other contracts, `genvm-lint` passes: [`data/genvm_lint.txt`](data/genvm_lint.txt)). `check_claim(data_url, readme_url, claim)` accepts only `raw.githubusercontent.com` URLs. Inside `gl.vm.run_nondet_unsafe`, each node:

1. fetches both files and records HTTP status, size and SHA-256 of each;
2. checks in code which of the claim's numbers occur in each file (`literal_data`, `literal_readme`);
3. asks its model, with the data file (up to 20,000 characters) and the README lines that mention the claim's numbers (context only) inside a fence, for `{"supported": bool, "value_found": str, "field": str}`.

A validator agrees with the leader only if status, sizes, hashes and literal checks are **equal**, `supported` is **equal**, and, when both say supported, the numbers in the two `value_found` strings **share at least one number**. A failed fetch is stored as `unavailable`, never as "not supported". `anchor_manifest(study, root, file_count, commit)` stores a study's manifest root without any web or model call. The contract cannot see its own transaction hash, so records carry an id and the id-to-transaction map lives in [`data/live_run.json`](data/live_run.json).

**Manifests.** `cvr.py manifest` hashes every git-tracked file of a study. The root is the SHA-256 of the sorted lines `<sha256>  <size>  <path>`. The nine roots are in [`data/manifests/`](data/manifests/) and were anchored on chain at kit commit `8d49c63`.

**Pinning.** All claim URLs point at kit commit `23792457446fb677a86774f84893f1a6b0a0a079` (the HEAD when the run started), not at `main`, so every validator and every later reader sees the same bytes. The data-file hash stored on chain for each of the 12 claims equals the file at that commit (verify.py, `per_claim[].sha_matches_file_at_ref`).

**Network etiquette.** One throttle in `cvr.py` spaces every HTTP request at least 1.7 s apart (under 36 a minute); receipts are polled every 6 s. 29 transactions in total, well under the 120 allowed.

**Round history.** Receipts show only the final round. `cvr.py history` reads every check transaction back with `gen_getTransaction` and decodes, for each round, the leader's own equivalence output (its verdict) and every seat's vote and model ([`data/history.json`](data/history.json)). Validators' own verdicts are not published by Studio; only their votes are.

## 2. Results, main run

| ID | Study | Claim (short) | Truth | Consensus | Rounds | Stored verdict | Number found | Literal check in data | Final-round votes a/d/t/i | Tx |
|---|---|---|---|---|---:|---|---|---|---|---|
| C01 | vote-independence | 4,945 and 21,627 five-validator rounds | true | MAJORITY_AGREE | 1 | supported | 4945, 21627 | pass | 3/0/0/2 | [0x9f6f83bd…](https://explorer-studio.genlayer.com/tx/0x9f6f83bd3b76479cd0f484336db345e3d8ab416bfe715fe9e4c452573ccadfb1) |
| C02 | bradbury-consensus | 238 finalized; 233 (97.9%) MAJORITY_AGREE | true | MAJORITY_AGREE | 1 | supported | 238, 233, 97.9 | fail (97.9 derived) | 3/0/0/2 | [0x8780dda4…](https://explorer-studio.genlayer.com/tx/0x8780dda4701dbb8d78a632a4b3db5b78eece14a8ad336742cb44be222beb54ca) |
| C03 | slash-enforcement | 12 slashes, 128 to 361 blocks in, median 226 | true | MAJORITY_AGREE | **2** | supported | 12, 128, 361, 226 | pass | 3/2/0/0 | [0xd6ad7b3d…](https://explorer-studio.genlayer.com/tx/0xd6ad7b3dcfcc741cef73b00898bae64a98eb7f9996d61b582a36543121090f20) |
| C04 | determinism-replay | 1,451 of 1,465 replays reproduced | true | MAJORITY_AGREE | 1 | supported | 1451, 1465 | pass | 3/0/0/2 | [0xd924a7eb…](https://explorer-studio.genlayer.com/tx/0xd924a7ebcae77e69c8febb81e09d0fb60ebc6da06b3d0992f226ec4f7ea7111e) |
| C05 | verdict-cost | 408 transactions, 1,965 LLM calls | true | MAJORITY_AGREE | 1 | supported | 408, 1965 | pass | 3/0/0/2 | [0x9b4939e5…](https://explorer-studio.genlayer.com/tx/0x9b4939e51daf93b4e7de02f7ad5cdd23609cdc7f5378bdf20d78edaaaa322d88) |
| C06 | verdict-cost | 898 of 3,066 seats (29%) cancelled | true | MAJORITY_AGREE | 1 | supported | 898, 3066, 29 | fail (898 derived) | 3/1/0/1 | [0xb379470a…](https://explorer-studio.genlayer.com/tx/0xb379470adf1dc695fb2e4fab85b281ec6f673864cbd90e771bba005e755ea865) |
| C07 | idleness-bans | 6 bans on Bradbury, 224 retired | true | MAJORITY_AGREE | **2** | supported | 6, 224 | pass | 3/0/0/2 | [0xdc2146a5…](https://explorer-studio.genlayer.com/tx/0xdc2146a5a78d5b4ea2c0111a8157053b220a03600655201edfe4811d9dec4b41) |
| C08 | studio-validators | 1,380 of 5,345 rounds (26%) leader ERROR | true | MAJORITY_AGREE | 1 | supported | 1380, 5345, 26 | fail (26 derived) | 3/0/0/2 | [0x1a32084b…](https://explorer-studio.genlayer.com/tx/0x1a32084be235afb27ac6d9a83416ce034d544d7178e38f0d2b4921683ab0eddb) |
| C09 | three-strikes | every first ban on the third strike: 441 of 441 | true | **UNDETERMINED** | **4** | none stored | (leaders: 441) | pass | 1/3/1/0 | [0x67a8dd34…](https://explorer-studio.genlayer.com/tx/0x67a8dd34bdb901b7ab4a41faad6e024ea6a6129d2f3bbe4c2db91a36d4a4dc54) |
| C10 | reveal-timing | final reveal decisive in 0.52% to 2.53% of 4,945 rounds | true | MAJORITY_AGREE | 1 | supported | 4945, 0.52, 2.53 | pass | 3/0/0/2 | [0x7b57a531…](https://explorer-studio.genlayer.com/tx/0x7b57a53187b788de460b4a6f4d8e90dd6131ae8d67f880a02fa26c9e9f0c5edc) |
| F01 | vote-independence | **4,954** and 21,627 rounds | false | MAJORITY_AGREE | 1 | **not supported** | 4945, 21627 | fail | 3/0/0/2 | [0xeff46566…](https://explorer-studio.genlayer.com/tx/0xeff46566ae43985eef5e74b614e5cf076d9febce1be308ae94a339c66a6804e4) |
| F02 | determinism-replay | **1,465** of 1,465 replays reproduced | false | MAJORITY_AGREE | 1 | **not supported** | 1451, 1465 | **pass** | 3/0/0/2 | [0xf7b2390f…](https://explorer-studio.genlayer.com/tx/0xf7b2390fa8a73aa2dfddc137e1bf0957fe10baca7d0b5f481bc2c3ba4381b952) |

Full rows: [`data/results.csv`](data/results.csv) (one row per claim, with data-file SHA-256, field used and vote counts). "a/d/t/i" = agree / disagree / timeout / idle in the final round; idle seats were cancelled by Studio once a quorum was reached. Contract deploy: [0xff292a14…](https://explorer-studio.genlayer.com/tx/0xff292a149b5d3976ef023839c284aaeb024e01843e6280e61102eb77fb798e3b).

What the table shows:

1. **The false controls were caught, including the one a text search misses.** For F02 both numbers occur in the file, so the in-contract literal check passed; the models read the file and reported what it actually says (1,451 exact of 1,465). The literal check alone would have accepted F02. The literal check is still worth recording as a deterministic second signal, but on its own it is neither sufficient nor necessary: it passed F02 (false) and failed three true claims whose numbers are derived (C02, C06, C08).
2. **Every leader was right on direction, almost every time.** In 29 of 30 rounds across all check transactions the leader's own verdict matched the truth (`leader_verdicts_all_rounds`). The one miss is the repeat of C06 (below).
3. **Disagreement came from validators, and sometimes from the leader's own node.** In C09 all four leaders (three different model families) said "supported, 441", yet each round was rejected. In 6 of 30 rounds the leader's own node, re-checking as a validator with the same model, voted against its own output ([`data/history.json`](data/history.json)). The file bytes are pinned and the hashes must match, so these are verdict-level disagreements: a "no", or a "yes" quoting none of the same numbers. Studio does not publish validators' own answers, so which of the two it was is not known.
4. **C09's disagreement mirrors a caveat the study itself states.** The data file holds two counts: 441 of 441 counting by recording epoch, and 409 of 450 counting by the event's epoch field (README line 14). A model reading "every first ban ... 441 of 441" can reasonably say the file does not support "every". Rewording the claim to name the counting rule (follow-up C09b) did not settle it: also undetermined after 4 rounds, with `gpt-6.1-sol` seats voting against in every round.

## 3. Stability: repeats and a follow-up

| ID | Kind | First run | Repeat | Same outcome? | Tx |
|---|---|---|---|---|---|
| C03 | repeat (first run contested) | supported (2 rounds) | **undetermined** (4 rounds) | no | [0xd5f1e3bf…](https://explorer-studio.genlayer.com/tx/0xd5f1e3bf119b1175eea0f6900917f3046ef9c18004c1abf3bf91df107caf6c5d) |
| C06 | repeat (first run contested) | supported | **not supported** (MAJORITY_AGREE; leader quoted 3066, 2168) | no; a true claim stored as false | [0x9bda899b…](https://explorer-studio.genlayer.com/tx/0x9bda899bac82db5d9a0e11252ff4daa822dda1dbdc50fcab7585743e21e05820) |
| C09 | repeat (first run contested) | undetermined (4 rounds) | supported (1 round, 3 agree / 2 disagree) | no | [0xbd91a699…](https://explorer-studio.genlayer.com/tx/0xbd91a699dad4e47acb17e70fd96c748837d41d2f1b3cedf352836316518ad369) |
| C01 | repeat (control) | supported | supported (1 disagree) | yes | [0x2fdf85ed…](https://explorer-studio.genlayer.com/tx/0x2fdf85ed351f60b91a91b4044c55bf926b9f42c5696acd09d61975db1e729312) |
| C08 | repeat (control) | supported | supported | yes | [0x1533de6e…](https://explorer-studio.genlayer.com/tx/0x1533de6e5ea7f3ad13fb4a53317513893b8396e9ee2dbd876cc6197c40d7d736) |
| F02 | repeat (control) | not supported | not supported | yes | [0x5f681733…](https://explorer-studio.genlayer.com/tx/0x5f6817335a1b3e455d1f431641214904f21bef481384f7f336bf0931fdeccf65) |
| C09b | follow-up (C09 reworded) | | undetermined (4 rounds) | | [0x5e3790eb…](https://explorer-studio.genlayer.com/tx/0x5e3790eb89c9e2fb8eb0092e7f5db981f74d51c93fba9f03ca8e54a2627fa274) |

Source: [summary.json](data/summary.json) `followups_and_repeats` (line 39) and [history.json](data/history.json). The repeats are a small sample (6 transactions), and the contested three were chosen *because* they were contested, so "3 of 3 changed" is not a rate. What it does show: a single consensus verdict on a claim that needs arithmetic (C06's 898 is not in the file) or carries a qualifier (C09's "every") is not reproducible, and one run stored a true claim as unsupported. The three claims whose numbers sit verbatim in the data file and whose first run was unanimous gave the same answer again.

**Validator votes by model, all 30 rounds** (summary.json `seat_votes_by_model_all_rounds`, line 176): `gpt-6.1-sol` seats voted agree 17, disagree 17; `gemini-3.5-flash-lite` 11 / 9; `claude-sonnet-5.5` 8 / 8; `gpt-oss-120b` 1 / 5; `deepseek-v4.1-flash-1017` 5 / 0. These counts mix easy and hard claims and are not per-model accuracy.

## 4. What this means for anyone using it

1. **Write claims that are checkable as written.** Put the numbers the file holds, not derived ones; name the field or the counting rule. Claims of that kind were unanimous and stable here.
2. **Treat one verdict as one sample.** For a claim that matters, submit it twice (or appeal) and accept only agreeing outcomes. Record UNDETERMINED as "not verified", never as false.
3. **Keep the deterministic parts deterministic.** File hashes and the literal number check are equal across validators by construction; only the model's yes or no varies. A stricter design could make derived arithmetic deterministic too (the contract computes sums and ratios from fields the model names).
4. **Anchor the data, not just the verdict.** A verdict with a stored file hash and a study manifest root can be re-checked by anyone later, even if GitHub changes.

## Limits

- **Small sample.** 12 main claims, 7 follow-ups and repeats, one evening on studionet. Rates above are counts, not estimates with intervals.
- **Studionet, not Bradbury.** Studio's validators, its quorum shortcut (idle seats) and its model mix are not the testnet's. Results on Bradbury may differ.
- **Validators' own answers are not visible.** Only votes are published, so the reason for each disagreement is inferred, not observed.
- **Claim strings were hand-shortened.** The extractor finds candidates and their source files; I trimmed them to one clause. The trimming is recorded per claim in `data/claims.json` (`origin`).
- **Model context.** The model sees at most 20,000 characters of the data file; all files used here are under 9 KB. Large files would need the contract to select fields first.
- **The README excerpt is context, and the prompt says so,** but a model can still be swayed by it. Fencing limits, but does not prove absence of, prompt injection from the fetched text.
- **Commit pinning is my choice**, not something the contract enforces: a caller can pass a `main` URL, whose bytes may change between validators.

## Reproduce

```bash
cd research/consensus-verified-research
pip install -r requirements.txt
./run_all.sh                      # offline: lint, extract, results, verify, MANIFEST.json, 54 tests, leak scan
LIVE=1 ./run_all.sh               # also rebuild manifests and resubmit to studionet (resumable; skips finished steps)
python cvr.py manifest ../<study> # SHA-256 manifest of any kit study
python cvr.py extract ../<study>  # its 1-3 headline claims with source file and lines
/tmp/glv/bin/python cvr.py history   # re-read every check transaction's rounds from studionet
python verify.py                  # independent re-derivation, PASS/FAIL per number
```

`submit` and `history` need genlayer-py >= 0.19. The throw-away signing key is created on first use in `~/.config/glkit/keys.json` under the role `cvr`, outside the repository, and is never printed. `python cvr.py leaks` scans this folder for any key from that file (result: clean).

## Verified and not verified

| Statement | Status | How |
|---|---|---|
| All headline numbers in this README | **Verified** | `verify.py` recomputes each from raw files: 80 of 80 PASS ([verify_report.json](data/verify_report.json)) |
| The 12 claims' truth values | **Verified** | Hand-written code per claim reads the data file at the pinned commit (`verify.py`, `gt_*`) |
| Data-file hashes stored on chain equal the files at commit `2379245` | **Verified** | `verify.py` via `git show` |
| The deployed contract source equals `contracts/claim_checker.py` | **Verified** | SHA-256 `b15c3e71…aef9` in `live_run.json` (deploy step) |
| Manifest roots anchored on chain equal roots recomputed from git | **Verified** | `verify.py`, 9 of 9 |
| Every file in `data/` and its inputs have the hashes in `MANIFEST.json` | **Verified** | `tests/test_lineage.py` |
| Contract logic (agreement rule, unavailable handling, false claims, bad arguments) | **Verified offline** | 32 contract tests: 7 run the contract in genlayer-test direct mode (GenVM v0.2.16 SDK) with real kit files as web payloads and mocked model replies; 25 test its helper functions |
| Live transaction outcomes, votes and round histories | **Read live** from studionet on December 4, 2026; saved in `data/live_run.json` and `data/history.json`, not re-fetched by the tests |
| Why validators disagreed on C03, C06, C07, C09, C09b | **Not verified** | Studio publishes votes, not validators' own verdicts; the explanation in section 2 is an inference |
| Behaviour on Bradbury or mainnet | **Not tested** | |

## Files

| Path | What |
|---|---|
| `contracts/claim_checker.py` | The Intelligent Contract (deployed as is) |
| `cvr.py` | CLI: `manifest`, `extract`, `submit`, `history`, `results`, `lineage`, `leaks` |
| `verify.py` | Independent verifier (no shared code) |
| `data/claims.json` | The 12 claims, follow-up and repeats, with README line and origin |
| `data/extracted_claims.json` | `cvr.py extract` output for the 9 studies |
| `data/manifests/*.json` | Per-study SHA-256 manifests and roots |
| `data/live_run.json` | Every transaction: hash, args, consensus result, votes, models, returned record |
| `data/history.json` | Every consensus round of every check: leader verdict, seat votes and models |
| `data/results.csv`, `data/summary.json` | Results per claim and the headline numbers |
| `data/verify_report.json` | PASS/FAIL per number |
| `data/genvm_lint.txt` | `genvm-lint check` output |
| `MANIFEST.json` | SHA-256, size, producer and input hashes of every data file and the contract |
| `tests/` | 54 offline tests (contract, CLI, manifests, lineage hashes, verifier, leak scan) |
