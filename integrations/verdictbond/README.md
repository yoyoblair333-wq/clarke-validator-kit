# VerdictBond: finality bonds on GenLayer verdicts, priced from receipt signals

> **Note for reviewers.** This is a research prototype and a small live demo on studionet (chain 61999). No real money is involved: bonds are denominated in play-money units that every address starts with, and the transactions paid testnet GEN fees only. The "appeal" in the demo is an application-level re-decision inside the contract, because GenLayer's own appeal could not be produced on studionet (see Method). If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: can anyone price the risk that a GenLayer verdict will not survive a second look? No kit tool prices it today: a counterparty that acts on an accepted verdict carries the risk unpriced. Answer: the receipt ranks that risk well, but on this data it does not pin down its level. Across 403 real studionet verdicts from five kit studies, each with at least one re-decision of the same question, a verdict whose receipt had no disagree vote was overturned by a fresh re-decision 3.6% of the time (284 verdicts); one with any disagree vote, 41% (78); one where no majority formed, 93% (8). A five-tier table built only from vote counts, rotations and leader-only mode, fitted on 54 questions and tested on 28 others, cut the Brier score by 27% against the base rate (Brier skill 0.27, 95% CI 0.11 to 0.32; AUC 0.81). It ranks risk well but its levels did not transfer: the test questions were overturned more often than the training ones, and premiums from the training table would have covered only 77% of expected claims (loss ratio 1.30; 1.24 without the one question that carries 63% of test overturns). The contract turns that table into a market: a buyer insures a standing verdict, an underwriter locks the payout, and settlement after the appeal window is plain arithmetic on stored state. Live on studionet, 65 transactions: 12 real verdicts, 12 bonds (7 CALM at 4.41%, 3 MURMUR at 35.93%, 2 CONTESTED at 36.67%), 10 underwritten, 12 appeals, 1 verdict overturned (a MURMUR one), and settlement paid that bond, expired 9 and refunded 2, with every unit accounted for. An independent verifier re-derives every headline number from raw data: 122 of 122 checks PASS.**

Date: December 4, 2026; live transactions 22:37 UTC on December 4 to 00:05 UTC on December 5. Network: studionet (`https://studio.genlayer.com/api`, chain 61999). Contract: [`contracts/verdict_bond.py`](contracts/verdict_bond.py), deployed at [`0x3F570b23A422976b8ee8D792973a887499C35121`](https://explorer-studio.genlayer.com/address/0x3F570b23A422976b8ee8D792973a887499C35121). Every transaction: [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md). Calibration: [`calibrate.py`](calibrate.py) → [`data/calibration.json`](data/calibration.json), [`data/verdicts.csv`](data/verdicts.csv). Headline numbers: [`data/summary.json`](data/summary.json). Independent verifier: [`verify.py`](verify.py) → [`data/verify_report.json`](data/verify_report.json). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) (63, offline). One command reproduces every number: `python3 reproduce.py` (or `make reproduce`). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

Field names are paths in [`data/summary.json`](data/summary.json). "PASS" means `verify.py`, which shares no code with the library, the contract, `calibrate.py` or `evaluate.py`, re-derived the number from raw data and found it equal.

**Calibration study** (`calibration.*`)

| What | Result | Field | Verify |
|---|---:|---|---|
| Verdicts with at least one re-decision of the same question / questions / appeal pairs | 403 / 82 / 3,916 | `n_verdicts`, `n_questions`, `n_pairs` | PASS |
| Chance one re-decision disagrees, all verdicts | 13.4% | `overall_overturn_rate` | PASS |
| ...receipt with no disagree vote, one round, validators voted (284 verdicts) | **3.6%** | `signals_all[0]` | PASS |
| ...any disagree vote, majority reached (78) | **41.1%** | `signals_all[1]` | PASS |
| ...no majority (8) | **93.5%** | `signals_all[5]` | PASS |
| ...leader-only run, no validator checked it (33) | 12.4% | `signals_all[6]` | from summary |
| ...any timeout vote (38) / none (365) | 14.6% / 13.2% | `signals_all[7..8]` | from summary |
| Split by question: train / test questions (verdicts) | 54 (263) / 28 (140) | `train_questions`, `test_questions` | PASS |
| Test Brier: base rate / tier table / 7-feature logistic | 0.200 / **0.146** / 0.128 | `brier_base`, `brier_tier`, `brier_logistic` | PASS / PASS / from summary |
| **Brier skill score of the tier table on test** | **0.27** (95% CI 0.11 to 0.32) | `bss_tier`, `bss_tier_ci95` | PASS (CI from summary) |
| ...logistic regression, for comparison | 0.36 (0.17 to 0.42) | `bss_logistic` | from summary |
| Test AUC: tier table / logistic | 0.81 / 0.84 | `auc_tier`, `auc_logistic` | PASS / from summary |
| Expected calibration error on test: tier / logistic | 0.12 / 0.08 | `ece_tier`, `ece_logistic` | from summary |
| Overturn rate, train / test | 8.2% / 23.1% | `train_base_rate`, `test_overturn_rate` | PASS |
| **Test loss ratio** (expected claims ÷ premiums, if every test verdict had carried a bond) | **1.30** | `test_loss_ratio_all` | PASS |
| ...without `ml:B2`, the question with 63% of test overturn mass | BSS 0.17, loss ratio 1.24 | `test_without_top_question` | PASS |
| Contract's price table equals the train fit, all 5 tiers | 5 of 5 | `tier_table_bps` | PASS |

**Live demo** (`live.*`)

| What | Result | Field | Verify |
|---|---:|---|---|
| Transactions sent (cap 100) / decided `MAJORITY_AGREE` | 65 / 65 | `tx_sent`, `decided_majority_agree` | PASS |
| Real verdicts decided by the contract / matching the dataset's label | 12 / 11 | `cases_opened`, `verdicts_matching_gold` | PASS / from summary |
| Bonds issued, by tier | 12: 7 CALM, 3 MURMUR, 2 CONTESTED | `bonds_issued`, `tiers` | PASS |
| Stated signals equal the verdict's own receipt (pricing signals) | 12 of 12 | `signals_match_receipt` | PASS |
| Tier and premium follow the rules from those signals | 12 of 12 | `tier_and_premium_match_rules` | PASS |
| Bonds underwritten / appeals / verdicts overturned on appeal | 10 / 12 / **1** | `bonds_underwritten`, `appeals`, `overturned` | PASS |
| Settlement: PAID / EXPIRED / REFUNDED | 1 / 9 / 2 | `settled` | PASS |
| Units escrowed = units released | 121,200 = 121,200 | `units_escrowed`, `units_released` | PASS |
| Appeal deadline = open transaction's `created_at` + window | 12 of 12 | `deadline_is_created_plus_window` | PASS |
| Rule probes enforced (own bond, early settle, premium over max, double settle, issue and appeal after the window) | 6 of 6 | `probes_enforced` | PASS |

## Claims and how each is checked

Each claim is stated as the measurement and the threshold it must meet. The tier rule, the question-level split and the price formula were fixed in code before any test-set score was computed; the thresholds below were written down after the analysis was run, so this table is a scorecard, not a pre-registration in the strict sense. Command for all of them: `python3 reproduce.py`; the check that decides each row is named.

| # | Claim (what is measured) | Check | Threshold | Observed | Result |
|---|---|---|---|---|---|
| C1 | Overturn rate with any disagree vote minus rate with none | `verify.py` "overturn rate, …"; CIs `calibration.signal_rate_ci95` | gap > 20 points and question-bootstrap CIs not overlapping | 41.1% [25.7, 51.3] vs 3.6% [1.5, 6.5] | **PASS** |
| C2 | Tier table beats the base rate on held-out questions | `verify.py` "test Brier skill score, tier" | BSS > 0 and CI lower bound > 0 | 0.27 [0.11, 0.32] | **PASS** |
| C3 | Tier table ranks risk on held-out questions | `verify.py` "test AUC, tier" | AUC ≥ 0.70 | 0.81 | **PASS** |
| C4 | Tier levels are calibrated on held-out questions | `verify.py` "test observed rate <tier>" | within 10 points in every tier with ≥ 10 test verdicts | CALM 4.5, UNWITNESSED 5.8, MURMUR 20.3, CONTESTED 37.3 points off | **FAIL** |
| C5 | Premiums cover expected claims on held-out questions | `verify.py` "test loss ratio" | loss ratio ≤ 1.0 | 1.30 (1.24 without `ml:B2`) | **FAIL** |
| C6 | Null control: shuffled receipts carry no signal | `verify.py` "control: placebo …" (two independent shuffles) | placebo BSS 95th percentile < 0.05, real BSS above every placebo run | p95 0.010 / 0.008; max 0.023 / 0.021; real 0.27 | **PASS** |
| C7 | Control: presentation-only changes on clear disputes (judge-bias) produce no overturns | `verify.py` "control: judge-bias …" | overturn rate < 5% | 0.0% (96 verdicts, 12 questions) | **PASS** |
| C8 | The contract charges exactly the training fit | `verify.py` "contract: VB_TABLE …" | 5 of 5 tiers equal | 5 of 5 | **PASS** |
| C9 | Stated pricing signals equal each live verdict's receipt; tier and premium follow | `verify.py` "live: stated signals …", "tier and premium …" | 12 of 12 | 12 of 12 | **PASS** |
| C10 | Settlement follows the rule and conserves units | `verify.py` "settlement state/amounts", "units escrowed = units released" | every bond; in = out | 12 of 12; 121,200 = 121,200 | **PASS** |
| C11 | Chain state agrees with the transactions | `verify.py` "cross-check: …" | balances and bond states equal | equal | **PASS** |
| C12 | Every rule probe reverts with its expected message | `verify.py` "rule probes enforced" | 6 of 6 | 6 of 6 | **PASS** |

## In plain language

A GenLayer verdict is not final the moment it is accepted. During the appeal window anyone can ask for a second, larger committee, and if that committee decides differently the verdict is replaced. Anything that acts on an accepted verdict early, a payout, a bridge, a loan, is betting that this will not happen. Today that bet has no price.

Insurers price a risk from its history: how often did things that looked like this go wrong? This project does the same for verdicts. The "looked like this" is the receipt every GenLayer transaction already has: how many validators disagreed, whether the leader had to be replaced, whether anyone timed out, how many model families voted, whether a majority formed at all. The "went wrong" is whether the same question, asked again, got a different answer. The kit already contains 403 studionet verdicts where the same question was decided more than once (repeats, translations, swapped party order, meaning-preserving rewrites), so the history exists.

What the history says is simple. A verdict nobody disagreed with almost always survives a second look (96%). A verdict with even one dissenting vote is close to a coin flip (59% survive). A verdict with no majority usually does not survive (7%). Timeouts and the number of model families add little once dissent is known.

The contract then sells cover. A buyer who depends on a verdict pays a premium for a payout if the verdict is overturned before its window closes. An underwriter takes the other side by locking the payout. After the window, anyone calls `settle`, and the contract pays one side or the other by comparing two stored strings. No model is asked anything at settlement.

## How it works

```
open_case(case_id, question, labels)    validators decide the question (glshield on the text); the appeal window opens
quote(payout, signals)            view: tier and premium from the receipt's signals
issue_bond(case_id, payout, signals, verdict_tx, max_premium)
                                  buyer, inside the window: premium escrowed; insures the verdict standing now
underwrite(bond_id)               anyone but the buyer, inside the window, while that verdict still stands: payout locked
appeal(case_id)                   anyone, inside the window, once: a fresh validator set decides the same stored question;
                                  its answer becomes the standing verdict
settle(bond_id)                   anyone, after the window: PAID if the standing verdict differs from the insured one,
                                  EXPIRED if not, REFUNDED if never underwritten
```

**Signals.** `{"rounds", "rotations", "disagree", "timeouts", "families", "leader_only", "undetermined"}`, all read from the receipt of `verdict_tx` (the `open_case` transaction). A contract cannot read receipts, so the buyer states them; the underwriter accepts them by underwriting, and `verify.py` checks every stated signal against the raw receipt.

**Tiers** (pre-registered in [`verdictbond.py`](verdictbond.py) `vb_tier`, first match wins) and the price the contract charges, fitted on the training questions only:

| Tier | Rule | Risk | Load (1 posterior SD) | Margin | Premium rate |
|---|---|---:|---:|---:|---:|
| UNDETERMINED | no majority | 65.68% | 17.94% | 1% | 84.62% |
| UNWITNESSED | leader-only run | 14.15% | 7.11% | 1% | 22.26% |
| CONTESTED | 3+ disagree votes or a leader rotation | 25.65% | 10.02% | 1% | 36.67% |
| MURMUR | 1–2 disagree votes | 25.81% | 9.12% | 1% | 35.93% |
| CALM | no disagree vote | 2.35% | 1.06% | 1% | 4.41% |

`premium = ceil(payout × (risk + load + margin) / 10,000 bps)`. Risk is the tier's training overturn rate shrunk toward the training base rate with two pseudo-verdicts; load is one posterior standard deviation, so thin tiers cost more. MURMUR and CONTESTED came out nearly equal on the training questions (27.6% and 27.8% observed), so I kept the pre-registered split rather than merge them after looking.

**Settlement** is `vb_settlement`: it reads the bond's state, the case's deadline and two verdict strings. Units in = units out for every bond (tested on every path, and verified on the live run).

**glshield.** The question text is untrusted user input and goes to a model, so every decision runs through [glshield](../glshield/) `gls_run` (inlined by `build.py` from its own folder): sanitised, fenced, strict JSON schema `{"verdict": one of the labels}`, validators agree only on the same sanitised digest, status and answer. A reply outside the schema stores `<NO_VERDICT>`, which cannot be insured.

## Method

**The event.** GenLayer's own appeal is the insured event in principle, but the kit's corpus has no appealed studionet transaction, studionet's finality window is 30 seconds, and the kit's [fee-estimate-accuracy](../../research/fee-estimate-accuracy/) study could not get one appeal through in eight attempts (`CanNotAppeal`). On Bradbury, the 33 appeals in the kit's scans overturned nothing ([appeal-window](../../research/appeal-window/)), so there is no in-protocol overturn data to calibrate on either. I therefore use the closest observable: **a re-decision of the same question by a fresh validator set**. For verdict *i* of question *g*, each other decision *j* of *g* is one "appeal"; y<sub>ij</sub> = 1 if it differs. q<sub>i</sub> = mean<sub>j</sub> y<sub>ij</sub> is the verdict's empirical overturn rate, and each verdict has weight 1, split evenly over its pairs. An in-protocol appeal uses a larger committee (N+2) and so is probably less noisy than a same-size re-decision; read the rates as an upper-side proxy.

**The corpus** ([`vbtools/corpus.py`](vbtools/corpus.py), read-only from the other kit folders):

| Kit study | Verdicts / questions | What "the same question" means there | Value compared |
|---|---:|---|---|
| [multilingual-consensus](../../research/multilingual-consensus/) | 126 / 12 | one case in six languages, repeats | `outcome` |
| [judge-bias-replication](../../research/judge-bias-replication/) | 96 / 12 | one dispute, order swapped, padding or authority claims added | the **party** chosen (positions mapped back) |
| [glmorph](../../tools/glmorph/) | 74 / 9 | original, two controls and meaning-preserving rewrites | verdict list (digests dropped) |
| [jury-vs-single](../../research/jury-vs-single/) (+ glmorph's jury seeds) | 69 / 35 | one LegalBench item, jury and single-model arms | yes / no |
| [prediction-market-resolution](../../research/prediction-market-resolution/) | 38 / 18 | one market question, re-run passes | the study's decoded label |

Transactions that produced no verdict (input rejected, VM error) are dropped; transactions without a majority keep the value `<UNDETERMINED>`. Questions with only one decision are dropped. Signals come from my own receipt reader ([`vbtools/receipts.py`](vbtools/receipts.py)), which handles the kit's trimmed `rounds` shape and the raw `consensus_history` shape.

**Split.** By question, never by transaction, with no randomness: question *g* is test if `sha256("verdictbond/split/v1|" + g) mod 10 < 4`. Nothing was tuned on test. Models: the training base rate (no signals), the tier table, and a ridge-regularised logistic regression on seven features (log disagree, any rotation, undetermined, leader-only, any timeout, families, rounds) for comparison. Scores on test: pairwise Brier (the closed form (p−q)² + q(1−q) in `calibrate.py`; explicit pairs in `verify.py`), Brier skill score against the base rate, weighted ROC AUC over pair events, expected calibration error. 95% intervals: 2,000 bootstrap resamples of test questions (seed 20261204). Robustness: leave one corpus out, and the test set without its dominant question.

**Live demo** ([`scripts/live_run.py`](scripts/live_run.py)). Twelve jury-vs-single items, fixed in [`vbtools/cases.py`](vbtools/cases.py) before the run: four whose earlier decisions disagreed with each other, three whose earlier decisions agreed but missed the dataset's label, five calm. Bonds were priced only from each verdict's own live receipt, never from that history. Window 4,800 s, payout 10,000 units per bond, two bonds deliberately left un-underwritten. Etiquette: throw-away keys under the role prefix `verdictbond-` in `~/.config/glkit/keys.json`, written only under `keys.json.lock` and never printed; at most one HTTP request every 2.5 s (24 a minute); a User-Agent on every request; every hash saved before waiting, and a step with a saved hash is looked up, never re-sent.

## Results

### 1. Which receipt signals predict that a verdict will not survive

All 403 verdicts (`calibration.signals_all`; the training-only table is in `data/calibration.json` → `signals_train`):

| Receipt signal | Verdicts | Questions | Overturn rate |
|---|---:|---:|---:|
| No disagree vote, one round, decided, validators voted | 284 | 68 | **3.6%** |
| Any disagree vote, majority reached | 78 | 27 | **41.1%** |
| ...1–2 disagree votes | 46 | 19 | 38.1% |
| ...3+ disagree votes (in this corpus, exactly the verdicts with a leader rotation) | 32 | 16 | 45.4% |
| No majority | 8 | 4 | **93.5%** |
| Leader-only run (nobody checked) | 33 | 32 | 12.4% |
| Any timeout vote / none | 38 / 365 | | 14.6% / 13.2% |
| 4+ model families in the last round / 4+ families and no disagree vote | 63 / 22 | | 28.5% / 5.3% |

Dissent is the signal. Timeouts carry almost nothing. Model-family count looks predictive alone (4+ families: 28.5%) but that is dissent in disguise: rotations bring in more families, and with no disagree vote the rate falls to 5.3%. The logistic regression agrees: its largest standardised coefficient is log(disagree) (1.58); rotations, rounds and families get small or negative weights once disagree votes are in.

### 2. Calibration on held-out questions

| Tier | Predicted (train fit) | Observed on test | Test verdicts / questions |
|---|---:|---:|---:|
| CALM | 2.4% | 6.9% | 82 / 23 |
| MURMUR | 25.8% | 46.2% | 26 / 7 |
| CONTESTED | 25.7% | 63.0% | 16 / 5 |
| UNWITNESSED | 14.1% | 8.3% | 12 / 12 |
| UNDETERMINED | 65.7% | 92.5% | 4 / 1 |

The order is right (AUC 0.81) and the Brier score improves by 27% (CI 0.11 to 0.32). The levels are not: four of five tiers were overturned more often on test than the training fit says. The test questions are harder than the training ones (23.1% against 8.2% overall), and one of them, multilingual case `ml:B2` (41 verdicts across six languages, split NO / UNCLEAR), carries 63% of all test overturns. Without it the skill score is 0.17 and the loss ratio 1.24: the under-pricing is not only that one question. Leaving each corpus out in turn, the tier table still beats the base rate on every held-out corpus (Brier skill 0.14 to 0.79, `leave_one_corpus_out_bss_tier`).

**What an underwriter would have seen.** Had every test verdict carried a 1-unit bond at the contract's prices, premiums would have averaged 17.8% and expected claims 23.1%: a loss ratio of 1.30 (`test_book` in `data/calibration.json`). CALM bonds, at 4.41%, ran at 1.56. The one-standard-deviation load was not enough. A refit on all 403 verdicts (`tier_table_all_data_reference`) would price CALM at 3.68% risk and MURMUR at 37.05%; I did not ship it, because nothing would then have tested it.

### 3. The live market

| Case | History in the corpus | Verdict | Receipt | Tier | Premium | Appeal | Settled |
|---|---|---|---|---|---:|---|---|
| rule-b08be018 | earlier decisions split | YES | calm | CALM | 441 | YES | EXPIRED |
| nli-2d181f48 | split | YES | 1 disagree | MURMUR | 3,593 | YES | EXPIRED |
| nli-fe22467f | split | YES | calm | CALM | 441 | YES | EXPIRED |
| rule-e1889fc8 | split | YES | 5 disagree, 1 rotation | CONTESTED | 3,667 | YES | EXPIRED |
| merger-0886f6f6 | agreed, off the label | YES | 1 disagree, 1 timeout | MURMUR | 3,593 | YES | EXPIRED |
| merger-f2c43ecc | agreed, off the label | NO | 7 disagree, 2 rotations | CONTESTED | 3,667 | NO | EXPIRED |
| nli-475029d7 | agreed, off the label | YES | 1 disagree, 1 timeout | MURMUR | 3,593 | **NO** | **PAID** |
| rule-3626e3fd | calm | NO | calm | CALM | 441 | NO | EXPIRED |
| rule-a9070b4e | calm | YES | 1 timeout | CALM | 441 | YES | EXPIRED |
| clause-344f4e03 | calm | NO | calm | CALM | 441 | NO | EXPIRED |
| merger-2df4e4d8 | calm | YES | calm | CALM | 441 | YES | REFUNDED (never underwritten) |
| rule-f9d67697 | calm | YES | calm | CALM | 441 | YES | REFUNDED (never underwritten) |

Premiums and payouts are in units of a 10,000-unit payout. The buyer paid 21,200 in premiums and got back 10,882 (one payout and two refunds); the underwriter locked 100,000 and ended 10,318 ahead. Every unit escrowed was released (121,200 = 121,200).

The one overturn came from a MURMUR verdict, the tier priced at 35.93%; no CALM verdict was overturned (0 of 7). With 12 cases that is consistent with the calibration, not evidence for it. The corpus history did not pick the flip either: none of the four "split" questions flipped, and the flip came from a question whose earlier decisions had agreed with each other but not with the label (the live first decision said YES, matching the label; the appeal said NO, matching the earlier decisions).

Rule probes, all reverted with the expected message: the buyer underwriting its own bond; settling before the window closed; a premium above the buyer's `max_premium`; settling a bond twice; issuing a bond after the window; appealing after the window.

### 4. Two independent derivations of every headline number

| Number(s) | Way A | Way B | Agree |
|---|---|---|---|
| Corpus counts, overturn rates, split, training table, test Brier, BSS, AUC, per-tier observed rates, loss ratios | `calibrate.py` with `vbtools/corpus.py` and `vbtools/receipts.py`, closed-form pairwise Brier | `verify.py`: own corpus reader, own receipt parser, explicit enumeration of all 3,916 appeal pairs | yes, to 1e-9 (`data/verify_report.json`) |
| Placebo control | `calibrate.py`, 200 shuffles, seed 20261206 | `verify.py`, 100 shuffles, seed 777, own code | yes: both p95 < 0.05, both max far below 0.27 |
| Live verdicts, tiers, premiums, appeals, settlements | runner decodes each receipt with genlayer-py's decoder → `evaluate.py` | `verify.py` decodes calldata and results from the raw transactions with its own decoder | yes |
| Final balances and bond states | the contract's own view reads after settlement (`balance_of`, `get_bond`, in `data/live_run.json` → `reads`) | sums implied by the decoded transactions | yes |
| Bootstrap intervals, logistic regression scores, ECE | `calibrate.py` only | — | **one way only**; not cross-checked |

### 5. Controls

- **Placebo (null).** Reassigning receipts to verdicts at random and refitting the tiers gives a test Brier skill score of −0.003 on average (95th percentile 0.010, maximum 0.023 over 200 shuffles; `calibration.placebo`), against 0.27 for the real receipts. Re-done in `verify.py` with its own code and seed: 95th percentile 0.008, maximum 0.021. The effect is not an artefact of the split or the shrinkage.
- **No-effect corpus.** In judge-bias-replication, 12 clear disputes were re-decided under order swaps, padding and authority claims; none of 96 verdicts differed from its question's other decisions (0.0%), and 94 of 96 receipts are CALM (1 MURMUR, 1 CONTESTED). Where there was nothing to flip, the corpus shows no flips.
- **Weak signal as an internal control.** Timeout votes, which reflect slow nodes rather than disagreement about the answer, barely move the rate (14.6% with, 13.2% without).

### 6. Uncertainty budget

| Headline | n | Interval | Main sources of error |
|---|---|---|---|
| 3.6% overturn with no disagree vote | 284 verdicts, 68 questions | 1.5% to 6.5% (question bootstrap) | clustering by question; the proxy event; studionet's model mix |
| 41.1% with any disagree vote | 78 verdicts, 27 questions | 25.7% to 51.3% | same; a few questions (`ml:B2`, `jury:rule-b08be018`) hold many verdicts |
| 93.5% with no majority | **8 verdicts, 4 questions** | 90.3% to 100% (bootstrap; too few questions for this to mean much) | very small n |
| BSS 0.27, AUC 0.81 on test | 140 verdicts, **28 questions** | BSS 0.11 to 0.32 | one question carries 63% of test overturns; one split only |
| Loss ratio 1.30 | 140 verdicts, 28 questions | not bootstrapped | same as above; it moves to 1.24 without `ml:B2` |
| Live: 1 of 12 verdicts overturned | **12** | 1.5% to 35.4% (Wilson) | LLM nondeterminism; one run, never repeated; studionet, not Bradbury or mainnet |
| Live: 0 of 7 CALM / 1 of 3 MURMUR / 0 of 2 CONTESTED overturned | **7 / 3 / 2** | 0–35.4% / 6.1–79.2% / 0–65.8% (Wilson) | the same; far too few to test the prices |
| Live mechanics (signals, tiers, settlement, conservation, probes) | 65 transactions | exact, deterministic | none from sampling; network flakiness would show as missing or failed transactions (there were none) |

The live run was done once. Repeating it would change the verdicts and the appeal outcomes (LLM nondeterminism is the thing being priced), but not the mechanics checks.

## How this differs from existing kit work

I searched every README in the kit (`grep -il` for insur, actuar, premium, finality, appeal risk, overturn, re-adjudicat, Brier, calibrat).

| Kit item | Its question | Overlap with VerdictBond |
|---|---|---|
| [tools/glmorph](../../tools/glmorph/) | Do meaning-preserving rewrites move a verdict? | **Material, and the reason the tiers lean on dissent.** It found that every moved verdict sat in a transaction with disagreeing validators (3 of 3, against 5 of 43; Fisher p = 0.004). Its 74 transactions are 18% of my corpus, so that finding is partly inside my training data: the tier rule was pre-registered with its result already known. New here: five corpora, a probability per tier tested on held-out questions, and a market that prices it |
| [integrations/bountyjudge](../bountyjudge/) | Neutral, appealable bug-bounty triage | **Moderate.** It observed that rotated verdicts were disputed by its answer key 5 times in 8 against 2 in 34, and pays only on finalization so an appeal can still change the outcome. VerdictBond prices the risk instead of waiting it out |
| [research/settlement-safety](../../research/settlement-safety/) | When is an accepted Bradbury verdict safe to act on? | **Complementary.** It measures *when* appeals arrive (30 of 31 in the first 3 minutes) from Bradbury event timing; VerdictBond estimates *how likely* a verdict is to change, from its receipt, on studionet. No data shared |
| [research/appeal-window](../../research/appeal-window/), [appeal-economics](../../research/appeal-economics/) | How appeal windows and appeal bonds behave on chain | **Small.** They describe GenLayer's appeal mechanics and bond payouts; they supply the facts that no studionet appeal and no Bradbury overturn exist to calibrate on. No risk model |
| [integrations/glsat](../glsat/) | Parametric crop insurance settled by validators | **Same settlement pattern, different peril.** Premium, cover, `settle()` by anyone after the period. Its peril is rainfall; VerdictBond's peril is consensus itself, and its price comes from a calibration, not a fixed rate |
| [multilingual-consensus](../../research/multilingual-consensus/), [judge-bias-replication](../../research/judge-bias-replication/), [jury-vs-single](../../research/jury-vs-single/), [prediction-market-resolution](../../research/prediction-market-resolution/) | Their own questions | **Data reused, read-only**, with their hashes in `MANIFEST.json`. None of them models verdict stability across studies or prices it |
| [research/validator-accuracy](../../research/validator-accuracy/) | What five-seat vote splits imply about validators | **Small.** Models vote splits on Bradbury, not whether a verdict survives a re-decision |
| [integrations/glshield](../glshield/) | Shield one model call | **Used as is**, inlined from its folder |

What is new: the re-decision overturn event as a calibration target across studies, the receipt-signal tier table with held-out Brier, AUC, calibration curve and loss ratio, and an Intelligent Contract that issues, underwrites and deterministically settles bonds on its own verdicts.

## Limitations and strongest counter-argument

**The strongest objection a GenLayer engineer would raise:** *"You did not measure appeals. You re-asked the same question to a same-size studionet committee and called a different answer an overturn. That measures LLM sampling noise. A disagree vote is itself a symptom of that noise, so of course it predicts it; the result is close to circular. Real appeals go to a larger committee, are filed selectively by people who expect to win, and on Bradbury 33 of 33 changed nothing."*

**My answer.** Mostly right, and the README is scoped to it. What is measured is stability under re-decision, not appellate overturn. It is not fully circular: the receipt is read from *one* decision and the outcome from *other, separate* decisions of the same question, so the signal predicts something it does not contain, and the placebo control rules out an artefact of the method. But two things genuinely limit it: (1) an appeal's larger committee should flip noisy verdicts less often than a same-size re-decision, and appellants choose which verdicts to appeal, so the in-protocol overturn rate conditional on an appeal could be well above or below these numbers; (2) the prices failed their own calibration test (C4, C5). The contract and the method are ready for real appeal data; the numbers in its table are not a price for GenLayer appeals and should not be used as one.

Other limits:


- **The insured event is a proxy.** A re-decision by a same-size committee is not a GenLayer appeal (larger committee, appeal bond, possibly different validators). No in-protocol overturn data exists on studionet or Bradbury to check the proxy against.
- **Small, clustered sample.** 403 verdicts but only 82 questions; one question (`ml:B2`) holds 41 verdicts and 63% of the test overturn mass. The UNDETERMINED tier has 8 verdicts from 4 questions, 1 of them on test. Intervals resample questions, but they are still wide.
- **The price levels did not transfer.** The ranking held on held-out questions; the levels did not (loss ratio 1.30). The shipped table is the training fit, deliberately, so that the test numbers describe what the contract charges.
- **The live demo is 12 cases.** One overturn says nothing about calibration. The "appeal" is an application-level re-decision inside the contract, once per case.
- **Signals are stated, not read, by the contract.** A contract cannot read receipts. The underwriter must check the receipt before underwriting; `verify.py` does that check after the fact.
- **One stated signal was wrong, harmlessly.** At bond time my receipt reader did not know studionet's newer `node_config.primary_model` shape, so all 12 bonds stated `families: 0`. Families is not a pricing input (the tiers use disagree votes, rotations, leader-only and majority), so no tier or premium changed; the reader is fixed, and `verify.py` reports families separately (`families_signal_match_receipt`: 0 of 12) from the pricing signals (12 of 12).
- **Play money.** Units have no value; there is no capital requirement, reserve or solvency check beyond each underwriter locking the full payout.
- **One operator, one run, studionet.** Studionet's model mix and its practice of cancelling seats once quorum is reached shape the receipts; Bradbury may differ.

## Reproduce

```bash
cd integrations/verdictbond
pip install -r requirements-dev.txt
python3 reproduce.py                 # everything below, offline, in order (also: make reproduce, ./run_all.sh)
python3 build.py --check             # contract is up to date with src/, verdictbond.py and ../glshield
genvm-lint contracts/verdict_bond.py
python3 calibrate.py                 # kit corpus -> data/verdicts.csv, data/calibration.json
python3 -m pytest                    # 63 tests, offline (GenVM direct mode for the contract)
python3 evaluate.py                  # -> data/summary.json
python3 verify.py                    # raw data -> data/verify_report.json
python3 vbtools/lineage.py check     # every hash in MANIFEST.json
python3 vbtools/lineage.py leaks     # no key from ~/.config/glkit/keys.json in this folder

# the live run (studionet, genlayer-py 0.19.x); resumable, looks up every saved hash before re-sending
/tmp/glv/bin/python scripts/live_run.py open      # deploy, 12 verdicts
/tmp/glv/bin/python scripts/live_run.py bonds     # receipts -> signals -> quotes -> 12 bonds, 10 underwritten, 3 probes
/tmp/glv/bin/python scripts/live_run.py appeal    # 12 appeals
/tmp/glv/bin/python scripts/live_run.py settle    # waits for the windows to close; 12 settlements, 3 probes
/tmp/glv/bin/python scripts/live_run.py fetch     # raw transactions -> data/tx/
```

## Verified and not verified

| Claim | Status | How |
|---|---|---|
| Every corpus number marked PASS above (counts, overturn rates, split, train table, test Brier, BSS, AUC, observed rates per tier, loss ratios) | **Verified** | `verify.py`: own corpus reader, own receipt parser, explicit appeal pairs |
| The contract charges exactly the training fit | **Verified** | `verify.py` parses `VB_TABLE` from the deployed source and compares it with its own fit |
| Every live number marked PASS above | **Verified** | `verify.py` decodes each raw transaction's calldata and result itself |
| Stated pricing signals equal each verdict's receipt; tier and premium follow from them | **Verified**, 12 of 12 | same |
| Appeals came inside the window and settlements after it | **Verified** from `created_at` | same |
| Bootstrap intervals, logistic scores, ECE | **Not re-derived**; from `calibrate.py` | |
| A re-decision approximates a GenLayer appeal | **Not verified**; no in-protocol overturn data exists to test it | |
| The tier table is well calibrated | **Refuted on test** for four of five tiers (under-predicts) | Results §2 |
| Behaviour on Bradbury | **Not tested** | |

## Files

| Path | What |
|---|---|
| `verdictbond.py` | The rules as pure functions: signals, tiers, the price table, quotes, labels, settlement |
| `src/verdict_bond.py` → `contracts/verdict_bond.py` | The contract; `build.py` inlines `../glshield/glshield.py` and `verdictbond.py`; passes `genvm-lint` |
| `vbtools/receipts.py`, `vbtools/corpus.py` | Receipt → signals; the read-only calibration corpus and the overturn label |
| `calibrate.py` | The study: split, tier fit, logistic comparison, scores, bootstrap, sensitivity |
| `vbtools/cases.py`, `scripts/live_run.py` | The 12 demo questions; the studionet run |
| `reproduce.py` (`make reproduce`, `run_all.sh`) | One command: rebuild, test, recompute and verify every number from raw data, then check hashes and scan for keys |
| `evaluate.py`, `verify.py` | Producer of `data/summary.json`; the independent verifier |
| `vbtools/lineage.py`, `vbtools/evidence.py` | `MANIFEST.json` and the leak scan; `docs/LIVE_EVIDENCE.md` |
| `data/` | `calibration.json`, `verdicts.csv`, `corpus_inputs.json`, `live_run.json`, `tx/` (65 raw transactions), `summary.json`, `verify_report.json` |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
