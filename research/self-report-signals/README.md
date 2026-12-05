# Self-report signals: can stated confidence or the "surprisingly popular" correction catch confidently wrong GenLayer verdicts?

> **Note for reviewers.** This is a replication study, not a vulnerability report. It sends 53 studionet transactions from a throw-away key: 1 deploy, 50 verdicts (one per item), and 2 on-chain scoring calls (the second is a repeat). Validators are named only by public studionet addresses. Hypotheses, pass rules and expected outcomes were fixed in [`data/prereg.json`](data/prereg.json) before the first transaction, and the runner refuses to send if that file no longer matches its SHA-256. **Two of the three pre-registered tests did not pass, as pre-registered.** They are reported below as they came out. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question.** Kit study [difficulty-aware-finality](../difficulty-aware-finality/) found verdicts that are unanimous and wrong, which no agreement signal can see. Two signals that do not come from agreement are cheap to add: ask every validator **how sure it is**, and ask it **what share of the other validators it expects to answer "yes"**. The second enables the surprisingly-popular (SP) rule of Prelec et al. (2017): pick the answer that is more common than people predicted. In this contract the leader returns `{label, confidence bucket, predicted yes-share}`, and consensus compares **only the label** (a custom validator check in code), so the self-reports ride along in every seat's receipt without splitting the vote.

**What the data say.** Neither signal caught the wrong verdicts, which replicates Denisov-Blanch et al. (arXiv 2603.06612) and Vishwarupe et al. (NeurIPS 2026 workshop) inside a live consensus protocol. (1) **Stated confidence did not separate W from R items:** AUROC **0.45** (95% CI 0.29–0.60; permutation p = 0.74; 17 W / 33 R). Mean leader confidence was 93.6% on W items and 92.9% on R items. Of the 6 verdicts that were unanimous and wrong in this run, 4 came with 99% confidence. In the 99% bucket, 18 of 22 leader verdicts were right (82%, CI 60–95%). (2) **SP fixed none of the 9 wrong W verdicts** (0/9, CI 0–34%) and broke none of the 30 right R verdicts. Over all 50 items SP changed exactly one verdict, and it turned a right answer into a wrong one (38 right before, 37 after). The structural reason was fixed before the data: on a unanimous round SP can never change the answer, and 6 of the 12 wrong verdicts were unanimous. (3) **The on-chain integer scorer works:** both `score()` transactions returned the offline Brier score, calibration tables, ECE and all 50 per-item SP labels exactly (2 of 2 identical). A constant confidence equal to the run's own accuracy (76%) had a *better* Brier score than the leaders' stated confidence (0.182 vs 0.211; Brier skill −0.16).

Date: 5 December 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (chain 61999). Contract: [`contracts/self_report.py`](contracts/self_report.py), deployed at [`0xe7D8fC8Aa60C07A8e7003ac6C257691D30658a53`](https://explorer-studio.genlayer.com/address/0xe7D8fC8Aa60C07A8e7003ac6C257691D30658a53), passes `genvm-lint` ([`data/genvm_lint.txt`](data/genvm_lint.txt)). Item set: the frozen `blindspot_v1.json` of sibling study [burden-flip](../burden-flip/) (SHA-256 `faab7384…9944c`, read only). Prior art: [`data/prior_art.md`](data/prior_art.md). Every number is in [`data/results.json`](data/results.json) and [`data/summary.json`](data/summary.json). [`verify.py`](verify.py) independently re-derives them (**51 of 51 checks agree**, [`data/verify_report.json`](data/verify_report.json)). One command: `python3 reproduce.py`.

## Claims table (pre-registered)

| # | Claim | Pre-set pass rule | Observed | n | Expected | Verdict |
|---|---|---|---|---|---|---|
| S1 | Leader stated confidence separates W from R | AUROC ≥ 0.70 (score = 100 − confidence) | **0.447** [0.292, 0.599]; permutation p = 0.74 (null mean 0.50, 95th pct 0.63) | 17 W / 33 R | not met | **not met** |
| S2 | SP-corrected labels fix W without breaking R | fix ≥ 25% **and** break ≤ 10% | fix **0 / 9** (0%, CI 0–34%); break 0 / 30 (0%, CI 0–12%) | 9 wrong W verdicts / 30 right R verdicts | not met | **not met** |
| S3 | On-chain Brier / calibration tables = offline | 100% identical, 2 transactions | **2 of 2** returns identical (every integer, all 50 SP labels) | 218 seat reports | met | **met** |

Controls (pre-registered): **permutation null**, 10,000 shuffles of the W/R labels: null AUROC mean 0.500, 95th percentile 0.633, observed 0.447. For S2, 10,000 shuffles of seat yes-shares across items: mean fix rate 0.2%, mean break rate 2.0%. **Constant-confidence baseline**: AUROC 0.5 by construction (stated confidence did slightly worse); Brier 0.182 at c* = 76% vs 0.211 for stated confidence.

Machine-readable: [`data/claims.csv`](data/claims.csv).

## Key numbers, each computed two ways

"Producer" is [`srs/`](srs/). "Verifier" is [`verify.py`](verify.py), which imports nothing from `srs/`. It re-derives the 50 items from the frozen file, reads each seat's label, confidence bucket and predicted share from the raw receipts **with a byte regex on the seat's stdout**, decodes the on-chain returns with its own calldata decoder, and recomputes with floating point and scipy's Mann–Whitney U.

| What | Value | `results.json` field | Second way |
|---|---:|---|---|
| Verdicts accepted / wrong / unanimous-and-wrong (W_run) / unanimous-and-right (R_run) | 50 / 12 / 6 / 29 | `accepted`, `accepted_wrong`, `W_run`, `R_run` | verifier: same |
| Wrong verdicts by frozen role | W 9 of 17 (6 unanimous); R 3 of 33 (0 unanimous) | `by_role` | verifier: same |
| S1 AUROC, W vs R (leader confidence) | 0.447 | `S1.auroc` | Mann–Whitney: identical to 1e-9 |
| S1 on this run's W_run vs R_run | 0.431 [0.24, 0.65] (6 / 29) | `S1_run` | same |
| S1 within leader label "no" / "yes" (label confound check) | 0.338 (11 / 7) / 0.500 (6 / 26) | `S1_label_no`, `S1_label_yes` | same |
| Any wrong verdict vs right, leader confidence | 0.554 [0.39, 0.71] (12 / 38) | `S1_any_wrong` | same |
| Predicted disagreement (from yes-share), W vs R | 0.497 [0.34, 0.66] | `S1_pred_disagree` | (producer only) |
| S2 fix / break | 0 of 9 / 0 of 30 | `S2` | verifier (float SP rule): same |
| SP over all 50: right before / after; changes; changes on unanimous rounds | 38 / 37; 1; 0 | `S2_all` | verifier: 0 flips on unanimous rounds |
| Brier (leader, 50) / (all seats, 218) | 0.211 / 0.232 | `S3_offline.*.brier_ppm` | float: same floor; on chain: same, twice |
| ECE (leader) / (all seats) | 0.220 / 0.204 | `S3_offline.*.ece_ppm` | float: same floor; on chain: same, twice |
| Constant-confidence Brier skill | −0.158 | `const_baseline.brier_skill` | verifier: identical to 1e-9 |
| Permutation p (S1) | 0.741 | `S1.perm_p` | verifier, own RNG, 4,000 shuffles: within 0.03 |

Leader calibration table (on chain = offline):

| Stated confidence | 60 | 80 | 90 | 95 | 99 |
|---|---:|---:|---:|---:|---:|
| Leader verdicts | 1 | 6 | 11 | 10 | 22 |
| Right | 0 | 6 | 7 | 7 | 18 |
| Accuracy | 0% | 100% | 64% | 70% | 82% |

## How it works

```
answer(item_id, question, text)                      one transaction per item
  leader  : LLM -> {"answer", "confidence", "share_yes"} -> buckets -> prints "SR-OUT v1 item=.. role=leader label=.. conf=.. share=.."
  each validator: same prompt, own LLM, prints its own SR-OUT line, votes agree  iff  own label == leader label
               (confidence and share are never compared, so they cannot split the vote)

score(name, text, sha256)                             integer only, every node computes identical bytes
  text = one line per seat report: L|V item gold label conf share
  -> Brier = sum((p_yes - gold)^2) in ppm^2, calibration bins, ECE, per item SP label:
     yes iff 100 * (#yes seats) > sum(predicted yes-shares); no iff <; tie keeps the leader label
```

- **Prompt.** The jury-vs-single instruction verbatim (answer "no" when the text does not establish "yes"), so the items keep the conditions under which they were wrong before. Two fields are added: confidence in {50, 60, 70, 80, 90, 95, 99} and yes-share in {0, 10, …, 100}.
- **Parsing.** The contract asks for plain text and parses the JSON itself (calldata cannot carry floats); out-of-range values become `na`.
- **Why SP cannot fix unanimous errors.** If all n seats say yes, 100·n ≥ any sum of n shares, so SP says yes (a tie keeps the leader). If all say no, 0 ≤ the sum, so SP says no. This was written into the pre-registration before any data. `tests/test_core.py` checks it exhaustively for small n, and the data agree (0 changes on unanimous rounds).

## Results in plain language

1. **Confidence is high everywhere and says nothing about error.** Leaders stated 95% or 99% on 32 of 50 verdicts. Wrong verdicts came with 99% (4), 95% (3), 90% (4) and 60% (1). The 6 unanimous-and-wrong verdicts stated 99, 99, 99, 99, 95 and 90. The AUROC on W vs R (0.45) is below chance, and the permutation null puts it squarely in the noise. Seat-level confidence was slightly informative (AUROC 0.59 over 218 seats, exploratory, CI ignores clustering), but that does not survive aggregation to the leader verdict.
2. **The label confound goes the other way.** Most W items have gold "yes" and were historically answered "no". Within "no" verdicts, W items got *higher* confidence than R items (AUROC 0.34, 11 vs 7). The model is most sure exactly when it applies the default-no rule wrongly.
3. **SP has nothing to work with.** Half of the wrong verdicts were unanimous, and SP provably cannot move those. On all 6 wrong non-unanimous verdicts (all wrong "no" with 1–2 correct "yes" dissenters among 5–6 seats), the seats' predicted yes-shares summed to more than the actual yes votes (170–260 against 100–200), so the correct "yes" was *less* popular than predicted, not more. SP changed one verdict in 50, from right to wrong.
4. **Predicted peer shares carry the same information as the vote.** As a detector, "I expect others to disagree with me" scored AUROC 0.50 for W vs R. A seat that is confidently wrong also expects its peers to agree, which is what correlated error predicts.
5. **The on-chain scorer is the useful artifact.** A contract can publish an exact, replayable Brier score and calibration table for its validators' self-reports, given gold canaries. Both runs matched the offline computation exactly. On this data the table is a warning: stated confidence scored worse than a constant.

## Post-hoc exploration (not pre-registered)

| ID | What | Result |
|---|---|---|
| X1 | Seat-level AUROC of 100 − confidence for wrong vs right seat labels | 0.586 [0.50, 0.67]; 58 wrong / 160 right seats (clustered within items) |
| X2 | Stated-confidence histogram, leader verdicts (wrong in brackets) | 60: 1 (1); 80: 6 (0); 90: 11 (4); 95: 10 (3); 99: 22 (4) |
| X3 | The single SP change | clause-1d4d34a7 (frozen W, gold yes): verdict yes (right), 4 of 6 seats yes but predicted yes-share summed to 410 → SP said no (wrong) |

## Method

1. **Items** ([`srs/data.py`](srs/data.py)). The frozen blindspot set has 17 W items (legal items with at least one accepted wrong round in earlier kit runs) and 34 matched R items (never wrong when accepted). The pre-registered rule keeps all W items and the 33 R items with match tier 1 or 2. It drops the one tier-3 item, `merger-b71e6575`, to reach n = 50. Question and text are taken verbatim from `jury-vs-single/data/items.jsonl`, checking the frozen file's per-line hashes. The blindspot file's SHA-256 is checked against its `.sha256` and against the value written in the pre-registration.
2. **Rounds.** The deciding round is the last consensus round of each transaction. Its seats are the leader, the leader's own validator-mode re-check (a separate model call that prints its own line), and every validator that printed a line. Idle seats print nothing and are excluded. In total, 218 of 300 seat slots carried a valid report. "Unanimous" means no disagree vote in the deciding round.
3. **Statistics.** AUROC with ties counted as 1/2. 2,000 stratified bootstrap resamples (seed 20261207). Clopper–Pearson intervals. Permutation nulls with 10,000 shuffles (seeds 20261205 and 20261206).
4. **Live** ([`srs/live.py`](srs/live.py)). A throw-away key under role `selfreport`, written only under an exclusive lock on `keys.json.lock` and never printed. At most 24 requests in any 60-second window, a custom User-Agent, and a resumable run: a job with a recorded hash is never re-sent. The runner process survived a session restart and finished on its own; no transaction was repeated. Transactions: 53 of the 62 cap (1 deploy, 50 `answer`, 2 `score`). All ended `MAJORITY_AGREE`. 9 answers needed a second or third round. Raw records are in [`data/live/transactions.jsonl.gz`](data/live/).

## Limitations and the strongest counter-argument

**Strongest counter-argument:** "Fifty items selected *because* the network was confidently wrong on them are the worst possible test bed for confidence. Of course it fails there. A real deployment sees mostly easy items, where confidence might still triage."

**Answer:** Partly right, and this is the population the question is about: a fast-path or escalation rule only has to catch these items. Even so, the test was not only on hard items. The 33 R items are matched easy items, and confidence still did not rank W below R (0.45). Over *any* wrong vs right verdict, AUROC was 0.55 [0.39, 0.71]. A larger, unselected sample could show a weak positive signal. It could not show one strong enough for the pre-set bar without contradicting the calibration table: at 99% stated confidence, the leaders were right 82% of the time.

Other limits:

- **Small n.** 17 W / 33 R. The S1 CI spans 0.29–0.60, so a true AUROC up to about 0.6 is not excluded. Only 6 W_run.
- **Selection.** W/R come from earlier runs with other leaders. In this run 8 of 17 W items were answered right, so S2 is measured on 9 items.
- **One prompt, one bucket scheme.** Coarse buckets (7 confidence, 11 share levels) and an instruction asking for both reports at once. Other elicitation styles (separate calls, log-probabilities, fine-tuned verbalizers such as ConfTuner) were not tried.
- **SP over 3–7 seats.** SP is designed for larger crowds. With a handful of seats, and the leader's re-check counted as a seat, its resolution is coarse. Sampling several answers per seat was not tried.
- **Pre-registration timestamp.** The hand-typed `written_utc` field says 01:42:00Z. The file was actually written at 01:41:03Z, and its hash was checked and recorded by the runner at 01:41:43Z, before the deploy (01:41:48Z) and the first verdict (01:42:42Z). The runner's recorded check time is the binding record (`tests/test_data.py`). The typed field overstates the write time by about a minute and was left unedited, because editing it would break the registration hash.
- **Network.** Studionet only, with the validator model mix it served on 5 December 2026. No Bradbury, Clarke or mainnet behaviour. No fee claim.

## Verified vs not verified

**Verified:**
- Every headline number, computed two ways ([`verify.py`](verify.py), 51 of 51 checks), with confidence buckets read by byte regex from raw receipts.
- The contract embeds `srs/core.py` verbatim. In GenVM direct mode it parses replies and compares only the label (`pytest`, 22 tests). On studionet, both `score()` returns equal the offline integers exactly.
- SP cannot change a unanimous round (exhaustive test; 0 cases in the data).
- `genvm-lint` passes. Leak scan: 0 hits for 159 keys over 57 files ([`data/leak_scan.json`](data/leak_scan.json)). SHA-256 of every public file is in [`MANIFEST.json`](MANIFEST.json).

**Not verified:**
- That stated confidence is useless in general. It is only shown uninformative on these matched W/R items at n = 50.
- SP with many samples per seat, other elicitation formats, or calibrated (fine-tuned) verbal confidence.
- Any network other than studionet.

## Reproduce

```bash
python3 reproduce.py              # offline: build -> prereg check -> analyze -> compare -> summary -> lint -> pytest -> verify -> leak scan -> MANIFEST
python3 reproduce.py --snapshot   # re-copy inputs from the sibling kit studies first (hashes re-checked)
python3 reproduce.py --live       # resume the studionet steps (needs /tmp/glv/bin/python; finished steps are not re-sent; cap 62)
```

## Data attribution

The items are LegalBench tasks (CC BY 4.0), as licence-checked in [jury-vs-single](../jury-vs-single/). The W/R selection is the sibling study's frozen `blindspot_v1.json`.
