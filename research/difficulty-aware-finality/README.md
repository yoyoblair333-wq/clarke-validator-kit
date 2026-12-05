# Difficulty-aware finality: a calibrated fast path for GenLayer verdicts, and where it breaks

> **Note for reviewers.** This is a mechanism proposal with a prototype, not a vulnerability report. It reads gold-labelled studionet receipts that six earlier kit studies saved and sends 12 studionet transactions from a throw-away key (integer arithmetic only; no model or web call). Validators are named only by public studionet addresses. Hypotheses, score weights and pass thresholds were fixed in [`data/prereg.json`](data/prereg.json) before any score or threshold was computed. **Four of the seven pre-registered tests did not pass.** They are reported below as they came out. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The problem.** Kit study [decorrelated-consensus](../decorrelated-consensus/) found that GenLayer validator errors share one item-difficulty factor. Choosing different committees does not help. A unanimous verdict can still be wrong. Adding appeals does not drive the wrong-final rate toward zero. If difficulty cannot be diluted, perhaps it can be **detected before finality**.

**The mechanism.** A contract scores each accepted verdict before it becomes final, using signals a receipt already has: the seat vote split, whether independent re-runs of the leader on the same or a paraphrased item gave the same answer, whether the proposal is UNKNOWN or INVALID, and whether the transaction already had a rejected or appealed round. The contract chooses its own threshold on a SHA-256-pinned set of gold-labelled canary rounds. It does this by Learn-then-Test fixed-sequence testing with an exact big-integer binomial test. Verdicts at or below the threshold **finalize fast**. The rest **abstain**: they go to an UNKNOWN verdict, a longer window or escalation. If calibration and live rounds are exchangeable, then with probability ≥ 1 − δ the error rate among fast-finalized verdicts is ≤ α ([THEORY.md](THEORY.md)).

**What the data say.** The math and the code hold up. On chain, all 891 decisions and all 11 outputs matched the offline computation, and the guarantee held in an exchangeable simulation (pytest). The empirical promise did not hold. (1) **At a 5% target, nothing could be certified.** The time-split calibration half had 15 rounds in the safest score bucket, and certifying 5% at 90% confidence needs at least 45 rounds with zero errors. (2) **Clustered rounds break the independence the guarantee assumes.** Over 500 random item-grouped splits, finalized verdicts were wrong 11.6% of the time at a 10% target. (3) **Task shift breaks it badly.** Calibrated on judge-bias, multilingual and prediction-market rounds and deployed on legal-reading rounds, it finalized 84 of 118 verdicts and **17 were wrong (20.2%, 95% CI 12.3–30.4%) against a 5% target**. (4) The root cause is measurable. **14 of the 68 wrong accepted verdicts (21%) look safe on every signal**: unanimous, substantive, first round, and every independent re-run gave the *same wrong answer*. The shared difficulty factor makes re-runs agree on the wrong answer too, so any agreement-based difficulty estimator is blind exactly where it matters. Two parts did work. On held-out later rounds the score separates right from wrong well (AUROC 0.96 against 0.52 for the vote split alone on the time-split test half). And **per-contract calibration fails safe**: a contract with no canaries of its own got no fast path and made 0 fast-path errors where the pooled rule made 17.

Date: 5 December 2026 (UTC). Author and inventor: Blair White (3books / ForeignRiches Capital, Clarke validator operator). Network: GenLayer studionet (chain 61999). Contract: [`contracts/difficulty_finality.py`](contracts/difficulty_finality.py), deployed at [`0x98Ee332eC5D198146C09c6260e512015cd13b4BA`](https://explorer-studio.genlayer.com/address/0x98Ee332eC5D198146C09c6260e512015cd13b4BA), passes `genvm-lint` ([`data/genvm_lint.txt`](data/genvm_lint.txt)). Pre-registration: `2026-12-05T00:45Z`; first transaction `00:48:26Z`. Theory: [`THEORY.md`](THEORY.md). Prior art: [`data/prior_art.md`](data/prior_art.md). One page: [`EXECUTIVE.md`](EXECUTIVE.md). Every number is in [`data/summary.json`](data/summary.json). [`verify.py`](verify.py) independently re-derives them (**54 of 54 checks agree**, [`data/verify_report.json`](data/verify_report.json)). One command: `python3 reproduce.py`.

## Claims table (pre-registered)

| # | Claim | Pre-set pass rule | Observed | n | Verdict |
|---|---|---|---|---|---|
| H1 | Guarantee with useful coverage, held out in time (score M1, α = 5%) | finalized error ≤ 5% **and** coverage ≥ 25% | **coverage 0%**: the first grid point (λ = 0) held 15 calibration rounds, p = 0.46 > δ = 0.10, so nothing was certified | 161 calibration / 179 test | **not met** |
| H1b | Validity under exchangeability: 500 random item-grouped splits | mean finalized error ≤ α at α = 5% and 10% | α = 5%: 4 of 500 splits finalized anything, mean error **11.8%**; α = 10%: 101 of 500, coverage 15.2%, mean error **11.6%** | 500 splits | **not met** |
| H2 | Beats the vote split alone at the same target (time split, α = 5%) | coverage gain > 0, cluster-bootstrap CI excludes 0, error ≤ α | 0% vs 0%: neither rule certified anything; gain 0 [0, 0] | 179 test, 45 families | **not met** |
| H3 | Guarantee under task shift (calibrate jbr+pmr+mlc, test jvs+odsec) | finalized error ≤ 5% | **20.2%** (17 of 84; CI 12.3–30.4%), coverage 71.2% | 222 / 118 | **not met** (pre-registered expectation) |
| H4 | On chain = offline | 100% identical | **11 of 11** outputs, **891 of 891** decisions incl. a repeat | 12 transactions | met |
| C1 | Shuffled-score null gives no gain | null coverage − vote-only coverage ≤ 0.02 | null coverage 0% in 200 shuffles | 200 | met (trivially: the vote-only baseline also certified nothing) |
| C2 | The score tracks difficulty (time split) | M1 tertile errors non-decreasing, learned M2 Brier skill > 0 | tertiles 0% / 0% / 36.7%; Brier skill 0.54 | 179 | met |

Machine-readable: [`data/claims.csv`](data/claims.csv); full outputs: [`data/results.json`](data/results.json).

## Key numbers, each computed two ways

"Producer" is [`dfin/`](dfin/). "Verifier" is [`verify.py`](verify.py), which imports nothing from `dfin/`. It re-parses the raw inputs with its own code and rebuilds the features from the text of the pre-registration. It uses scipy's floating-point binomial where the producer uses an exact integer test, scipy's Mann–Whitney U for AUROC, and its own reading of the raw studionet receipts.

| What | Value | `summary.json` field | Second way |
|---|---:|---|---|
| Rounds / accepted / accepted and wrong | 365 / 340 / 68 | `data.rounds`, `data.accepted`, `data.accepted_wrong` | verifier recount: same |
| Time split: M1 threshold at α = 5% and 10% | none (−1) | `S_time.M1_a50.threshold`, `S_time.M1_a100.threshold` | verifier (scipy binomial): same |
| Time split: test AUROC, M1 / vote split | 0.958 / 0.519 | `S_time.auroc_M1`, `S_time.auroc_B1` | verifier (Mann–Whitney): identical to 1e-9 |
| Study split: M1 threshold, coverage, error among finalized | 250,000 ppm / 71.2% / 20.2% | `S_study.M1_a50.*` | verifier: identical |
| Study split: unanimity rule, coverage / error | 85.6% / 24.8% | `S_study.B0_unanimity.*` | verifier: identical |
| Study split, per-contract calibration: finalized | 0 of 118 | `S_study.M1_mondrian_a50.finalized` | verifier: same |
| Random splits, α = 10%: coverage / mean error / splits finalizing | 15.2% / 11.6% / 101 | `H1b.a100.*` | verifier, own split code: identical to 1e-9 |
| Wrong verdicts that look safe on every signal | 14 of 68 (21%); error among 170 safe-looking verdicts 8.2% | `X1.*` | verifier: same counts |
| Minimum calibration rounds to certify α = 5% at δ = 10%, 0 / 1 errors | 45 / 77 | `X4.a50.*` | verifier (scipy): same |
| On-chain outputs and decisions identical | 11 / 11, 891 / 891 | `H4.*` | verifier, recounted from raw receipts: same |

## How it works

```
 receipt of an accepted round ─┐
   a agree (incl. leader), d disagree                         v = 10^6·d/(a+d)
   k independent re-runs, j that answered differently         r = 10^6·j/k   (150,000 if k = 0)
   abstain (UNKNOWN/INVALID), appeal (round > 0)              s = min(10^6, 2v + r + 300,000·abstain + 200,000·appeal)
                               │
 canary rounds with gold ──► calibrate(name, text, sha256, "m1", α, δ)
                               │  walk λ = 0, 50k, … , 10^6; stop at first λ with P(Bin(m, α) ≤ k) > δ   (exact integers)
                               ▼
                       threshold λ̂ (or "never")
                               │
 new accepted verdict ──► decide(name, items) ──► FINALIZE if s ≤ λ̂, else ABSTAIN → UNKNOWN / longer window / escalate
```

- **Score.** Fixed integer weights, chosen before seeing results (no fitting). A learned ridge-logistic score (M2, task and leader priors from a fit fold) was pre-registered as a secondary score. It did not beat M1 (time-split AUROC 0.915 against 0.958; under task shift both were below 0.5).
- **Calibration.** Learn-then-Test with fixed-sequence testing over a pre-set ascending grid. The binomial tail is compared as an integer inequality, so every GenVM node computes the same bit. The guarantee holds for **any** score; a poor score only lowers coverage.
- **Per-contract (Mondrian) variant.** Each contract calibrates on its own canaries. Without enough of them the contract gets no fast path.

## Results in plain language

1. **The guarantee is sound but hungry for data.** At δ = 10%, certifying a 5% error rate needs at least 45 calibration verdicts with zero errors in the fast-path bucket (77 with one error, 105 with two). In the time split, the safest bucket of the early half held 15 rounds, so the rule certified nothing. In the later half, 136 of 179 verdicts landed in that bucket and none was wrong. So the score was right, but the calibration set was too small to prove it.
2. **Clustered rounds overstate the evidence.** Rounds of one item, one market question or one dispute case are correlated. The binomial test counts them as independent. Over 500 item-grouped random splits, finalized error averaged 11.6% at a 10% target, and at a 20% target it averaged 16.1% (exploratory). Calibrating on one round per item restores independence, but then too few units remain to finalize anything below 20%.
3. **Task shift breaks the guarantee, as pre-registered.** Judge-bias and multilingual rounds are almost never wrong (0 of 158 accepted). They taught the rule that "unanimous and re-runs agree" is safe. On legal-reading items, that pattern was wrong 14 times in 16. Fast-path error was 20.2%, against 24.8% for "finalize if unanimous" and 25.4% for "finalize everything". That is better than the baselines, but four times the target.
4. **The ceiling is the shared difficulty factor itself.** Across all 340 accepted verdicts, 14 of the 68 wrong ones (21%) are unanimous, substantive, first-round, and confirmed by every independent re-run. Among the 170 verdicts that look this safe, 8.2% are wrong (95% CI 4.6–13.4%). All 14 are legal-reading items, where 14 of the 16 safe-looking verdicts were wrong; the safe-looking dispute, multilingual and market verdicts were wrong 0 times in 154. An estimator built from agreement cannot see these errors. The kit's earlier finding (shared difficulty) therefore applies to *detection* as well as to *dilution*.
5. **What does work.** On the time-split test half, the score ranks risk well (AUROC 0.96, against 0.52 for the vote split alone; tertile errors 0% / 0% / 37%). At looser targets it dominates the vote split (exploratory, 300 random splits at α = 20%): 81% coverage at 16.1% error, against 25% coverage at 23.6% error for the vote split alone, which also missed its target in every split that finalized anything. Per-contract calibration turns the shift failure into a safe one: 0 fast-path errors (0 finalized) where the pooled rule made 17.

## Post-hoc exploration (not pre-registered)

These analyses came after the pre-registered results and are labelled as exploratory in [`data/summary.json`](data/summary.json) (`X1`, `X3`–`X6`).

| ID | What | Result |
|---|---|---|
| X1 | Wrong verdicts that look safe on every signal | 14 / 68; error among the 170 safe-looking verdicts 8.2% [4.6%, 13.4%] |
| X3 | Operating curve over 300 random item-grouped splits | α = 10%: coverage 14.6%, error 11.6%; α = 15%: 55.7% / 12.6%; α = 20%: 80.7% / 16.1%; α = 25%: 94.6% / 18.7% |
| X4 | Minimum calibration rounds (δ = 10%) | α = 5%: 45 / 77 / 105 / 132 for 0–3 errors; α = 10%: 22 / 38 / 52 / 65; α = 20%: 11 / 18 / 25 / 32 |
| X5 | Task-shift split without the odsec rounds (chosen because a jury had erred) | 68 / 92 finalized, 6 wrong (8.8% [3.3%, 18.2%]); still above 5% |
| X6 | AUROC of each signal on all 340 accepted verdicts | vote split 0.55; re-run disagreement 0.64 (243 with ≥ 1 re-run); abstain proposal 0.79; appeal round 0.58; combined M1 0.79 |

## How this differs from existing work

Full search and citations: [`data/prior_art.md`](data/prior_art.md).

| Existing | What it already does | What this adds |
|---|---|---|
| Jung, Brahman, Choi, *Trust or Escalate* (ICLR 2025); Li et al. (arXiv 2608.25824) | Selective LLM judging; binomial bound + fixed-sequence testing; guarantee on accepted judgments | Same statistics. New: consensus-receipt signals, integer on-chain implementation with a pinned calibration set, test on multi-validator receipts under time, grouping and task shift |
| Badshah et al., *SCOPE* (arXiv 2602.13110); Yadkori et al. (2405.01563) | Error rate among non-abstained judgments ≤ α; position-swap or resampling consistency as the signal | Cross-validator re-runs as the consistency signal, and evidence that consistency fails on shared-difficulty items |
| Wang et al., *Conformal Social Choice* (arXiv 2604.07667) | Act-or-escalate for debating agents with set-coverage guarantees | Controls error among committed verdicts directly, from vote counts, on chain |
| Bai & Jin, *SCoRE* (arXiv 2603.24704); Jin & Candès (JMLR 2023) | Selective risk / FDR control with e-values or conformal p-values; covariate-shift weights | The weighted extension is the obvious fix for H3; not implemented here |
| Park, Bastani, Kim, *ACon²* (USENIX Security 2023) | Conformal consensus for price oracles in Solidity; "I don't know" output | LLM-judge verdicts, guarantee on finalized verdicts |
| Kleros, UMA, GenLayer Optimistic Democracy | Escalation by paid appeals or fixed windows | A calibrated, per-verdict decision on whether the fast path is allowed |

**Overlap verdict.** The statistics are existing work: LTT, the binomial bound, fixed-sequence testing and selective judging with a guarantee. So is re-run consistency as a signal. New here: the consensus-receipt score; an on-chain, integer-exact calibrate-and-decide contract with a hash-pinned canary set; the per-contract fallback that abstains without data; and a pre-registered test on real consensus receipts that measures how the guarantee fails (clustering, task shift) and why (agreement-based signals cannot see shared difficulty). No kit study proposes a pre-finality fast-path rule.

## Method

1. **Data** ([`dfin/data.py`](dfin/data.py)). The gold-labelled rounds come from [peer-prediction-scoring](../peer-prediction-scoring/): 339 rounds from jury-vs-single (jvs), judge-bias-replication (jbr), prediction-market-resolution (pmr) and multilingual-consensus (mlc). Added to them is every [replicate-od-security](../replicate-od-security/) "judge" round in which a leader answered yes/no (odsec, 26). Of the 365 rounds, 340 were accepted by a majority. Those are the verdicts that could become final. 68 of them were wrong. The inputs are byte copies with SHA-256 hashes in [`data/inputs/SOURCES.json`](data/inputs/SOURCES.json).
2. **Re-runs.** For each round, the independent re-runs are the other transactions on the same item or paraphrase family (the same LegalBench item, the same dispute case across orders and manipulations, the same multilingual case across languages, the same market question). They are taken **only from the same data half**, so test information never reaches calibration.
3. **Splits** (pre-registered). Time: the earliest 50% of rounds calibrate, the rest are tested. Study: jbr + pmr + mlc calibrate, jvs + odsec are tested. Random: 500 splits by item family.
4. **Statistics.** Clopper–Pearson intervals for error rates. A family-cluster bootstrap (2,000 resamples) for H2. 200 seeded shuffles for C1.
5. **Live** ([`dfin/live.py`](dfin/live.py)). One throw-away key under role `difffinal`, written only under an exclusive lock on `keys.json.lock` and never printed. Every request was spaced at least 2.6 s apart (fewer than 25 per minute) and carried a custom User-Agent. The run is resumable, with a hard cap of 30 transactions (pre-registered cap 80). The 12 transactions were: deploy, 5 calibrations (time M1 α 5% and 10%, time vote-only 5%, study M1 5% and 10%), 5 decision batches over all held-out accepted rounds, and 1 repeat. All ended `MAJORITY_AGREE`. Raw receipts are in [`data/live/`](data/live/).

## Limitations and the strongest counter-argument

**Strongest counter-argument:** "The guarantee is textbook conformal statistics, and on your data it either certified nothing or was violated. The only test where it 'worked' (C1) passed because nothing was finalized. Why would a contract author use this?"

**Answer:** Correct on the facts. That is the main result, and it is reported as such. The useful content is diagnostic and quantitative. (a) A contract that wants a certified 5% fast path must budget at least 45 to 105 independent canary items per task type, not per round. (b) Certification must happen per contract. Pooling across contracts is exactly what broke in H3, and the per-contract variant failed safe. (c) No agreement signal (votes or re-runs) can certify the items on which the network is confidently wrong. On this data that is 21% of all wrong verdicts. Driving error below the shared-difficulty floor needs a signal that is not agreement: evidence coverage, perturbation probes, or human escalation. The contract is a working, verified vehicle for whichever signal comes next, because the guarantee holds for any score.

Other limits:

- **Small and clustered sample:** 340 accepted rounds in 154 item families; most legal items appear once or twice.
- **Selection bias:** the odsec items were chosen because a jury had erred on them, which inflates the share of confidently wrong items in the legal half. Without them, the task-shift error was 8.8% (exploratory X5), still above 5%.
- **Re-runs are proxies:** "re-runs" are other transactions on the same or a paraphrased item, run by whichever leader the network chose. A contract that triggers k re-runs on purpose could see different behaviour.
- **Fixed-sequence start:** the pre-registered grid starts at λ = 0. A grid that started at a looser threshold, or a union-bound procedure, would behave differently. Neither was tried after seeing results.
- **Signals not available here:** rationale disagreement and evidence coverage were planned but are not in the saved receipts in a uniform form.
- **Network:** studionet only. No Bradbury, Clarke or mainnet behaviour. Studionet charges a flat fee, so no cost claim is made.
- **Related kit work:** `integrations/verdictbond` prices overturn risk after finality from the same kind of vote signals; this study gates finality itself. No data or code from it is reused.

## Verified vs not verified

**Verified:**
- Every headline number, two ways ([`verify.py`](verify.py), 54 of 54 checks).
- Exact integer binomial against scipy, tightness of the minimum calibration sizes, and the guarantee on simulated exchangeable data (400 repetitions; `pytest`, 23 tests).
- The contract embeds `dfin/core.py` verbatim. It returns the offline outputs in GenVM direct mode and on studionet (11 of 11 outputs, 891 of 891 decisions).
- `genvm-lint` passes. Leak scan: 0 hits against every key in `keys.json` (154 keys, 83 files; [`data/leak_scan.json`](data/leak_scan.json)).
- SHA-256 of every public file is in [`MANIFEST.json`](MANIFEST.json).

**Not verified:**
- A certified 5% fast path on real data (H1, H2 failed).
- Validity under clustering or task shift (H1b, H3 failed).
- Weighted (shift-aware) or cluster-aware calibration.
- Behaviour with deliberately triggered re-runs, evidence-coverage signals, or adversaries who game the score (for example by forcing unanimity).
- Bradbury, Clarke, mainnet, or any fee effect.

## Reproduce

```bash
python3 reproduce.py              # offline, under a minute: build -> evaluate -> contract -> plan -> compare -> summary -> lint -> pytest -> verify -> leak scan -> MANIFEST
python3 reproduce.py --snapshot   # re-copy inputs from the sibling kit studies first
python3 reproduce.py --live       # also re-run the studionet transactions (needs /tmp/glv/bin/python; <= 30 tx)
```

## Data attribution

The gold labels come from the cited kit studies. The jury-vs-single and replicate-od-security items are from LegalBench (CC BY 4.0), as licence-checked there. Judge-bias cases were written for that study. Prediction-market and multilingual items are as documented in their own folders.
