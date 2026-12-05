# First independent replication of a GenLayer Labs paper: the finite-panel certificate of "Aggregate Disambiguation Systems"

**Headline: the paper's Table 2 reproduces. Re-implemented from the paper text alone, the finite-panel certificate (Theorem 2.1, eq. 2) gave 0 coverage violations in 8,000 Monte Carlo runs, exactly as printed, and every printed power and mean-bound value falls inside our 95% intervals (for example 84.70% [83.05–86.25] against the paper's 83.75% for the powered independent design). Eight of nine pre-registered tests pass, none fail, and one (T6, the authors' 50 x 40 pilot ledger) could not be run because the ledger is not public. Ten times more runs (80,000) found 4 violations, all in the shared-row designs: a rate of 0.005% (95% CI 0.0014–0.0128%), far inside the theorem's 5% failure budget, so the printed "0" is a correct sample but not a structural zero. Two negative controls show the harness detects a broken certificate (500 of 500 runs violate). Applied to GenLayer verdict data already in this repository, the certificate certifies the 6 studionet consensus-noise-floor prompts at panel size K = 23 (K = 5 to 13 per prompt class), and certifies nothing on the 88 labelled legal items of jury-vs-single, because 3 to 12 votes per item is far below the 39 unanimous votes per item the certificate needs. The results were independently verified: a second script sharing no code re-derived all 64 checked numbers.**

Date: 5 December 2026. Author: 3books / ForeignRiches Capital, Clarke validator operator.
Paper: `papers/part-1-aggregate-disambiguation-systems.pdf` in [github.com/genlayerlabs/research](https://github.com/genlayerlabs/research) at commit `9ffae92cf4d102a8527a074eafbbd830af2ea721` (arXiv 2608.30805), SHA-256 `411048271c9c1a31fca4d65fc12efda038d60b5933c7311203e092d3e22cb48d`. Sections used: 2.4 (eq. 2, Theorem 2.1), 3.2 and Table 2, Appendix E.2 to E.4, Supplement S3, S4 and S6.

## What was tested, in plain words

The paper proposes a way to answer a practical question: *how many voters does a panel need so that its majority verdict matches what the whole voter population would decide, for most of the questions it will see?* You run a calibration experiment (A questions, M voters each), build an exact confidence interval for each question's "yes" rate, count the questions whose interval is safely on one side of 50% for a given panel size K, and subtract two explicit safety charges. The result, eq. (2), is a lower bound on the share of questions a K-voter panel gets right with error at most delta. Theorem 2.1 says this bound is honest (never above the truth) with probability at least 95% in the paper's settings, even if voters' answers are strongly correlated across questions.

We wrote that procedure from the equations, without the authors' code, and asked three things:

1. Does it reproduce the paper's own simulation table (Table 2)?
2. Does it fail when it should (negative controls)?
3. What does it certify on real GenLayer verdict panels that this repository already holds?

## Pre-registration

[`prereg.json`](prereg.json) fixes every claim, test, pass rule, seed and real-data rule. Its SHA-256 over the canonical JSON of `registration` is `bde785a1989573f5e7a85f93cf29927703d9bf93f7e0f9087621bdd1ecf8e45f`. It was committed on its own (commit `a33bb9b`, 5 Dec 2026 09:17 UTC) before any simulation or real-data computation was run, and both scripts refuse to run if it changes. The authors' companion code was not opened at any point.

## Results by pre-registered test

| Test | Claim (from the paper) | Our result | Verdict |
|---|---|---|---|
| T1 | Exact coverage is 0.30 for K <= 61 and 0.70 for K >= 81 (S4) | 0.30 / 0.70 at every K; confirmed in exact rational arithmetic | PASS |
| T2 | Table 2: 0/2000 violations in each of 4 designs (0/8000) | 0/2000 in each (0/8000); per-run violation rate 95% upper limit 0.18%, below the 5% budget | PASS |
| T3 | Table 2 "Target certified" at K = 301: 0.00%, 2.85%, 83.75%, 85.65% | all four inside our 95% Clopper-Pearson intervals (table below) | PASS |
| T4 | Table 2 "Mean bound" at K = 301: 0.497, 0.496, 0.610, 0.610 | all four inside our 95% t-intervals (table below) | PASS |
| T5 | Sizing rule A >= 513 and A >= 1803; Table S1 bounds 0.5735, 0.6135, 0.6335; Corollary E.8 example 0.406 | every number to the printed digits | PASS |
| T6 | Table S1 recomputed from the authors' 50 x 40 pilot ledger | ledger not publicly obtainable (see below) | NOT RUN |
| N0 | Null control: every question exactly at 50%, true coverage 0 | bound exactly 0 at every K in all 500 runs | PASS |
| N1 | Negative control: broken certificate (point estimate as interval, no safety charges) must violate | 500 / 500 runs violate (CP95 lower limit 99.3%); the correct certificate on the same runs: 0 | PASS |
| N2 | Negative control: voters drawn from a more polarised law than declared must violate | 500 / 500 runs violate | PASS |

S1 (secondary, reported only): the paper's stronger familywise variant (Theorem E.7) on the same runs had 3 violations in 8,000 (0.04%, inside its 5% budget) and, notably, much higher power in the powered independent design (99.8% vs 84.7%), with similar or slightly lower power in the other three.

### Table 2, ours beside the paper

Seeds: master `20261205` (2,000 runs per design), `20261206` (20,000 runs per design), NumPy `SeedSequence(...).spawn`, PCG64. Brackets are 95% intervals (Clopper-Pearson for shares, t for means).

| Design | A | M | rho | Violations (paper / ours) | Target certified, paper | Target certified, ours (2,000 runs) | Ours, 20,000 runs | Mean bound, paper | Mean bound, ours |
|---|---|---|---|---|---|---|---|---|---|
| Baseline | 500 | 1500 | 0.0 | 0/2000 / **0/2000** | 0.00% | 0.00% [0.00–0.18] | 0.00% [0.00–0.02] | 0.497 | 0.4977 [0.4967–0.4987] |
| Baseline | 500 | 1500 | 0.9 | 0/2000 / **0/2000** | 2.85% | 3.10% [2.38–3.96] | 3.08% [2.84–3.33] | 0.496 | 0.4964 [0.4929–0.5000] |
| Powered | 2000 | 3000 | 0.0 | 0/2000 / **0/2000** | 83.75% | 84.70% [83.05–86.25] | 84.18% [83.67–84.68] | 0.610 | 0.6100 [0.6095–0.6104] |
| Powered | 2000 | 3000 | 0.9 | 0/2000 / **0/2000** | 85.65% | 85.75% [84.14–87.25] | 85.78% [85.29–86.26] | 0.610 | 0.6094 [0.6087–0.6102] |

All four paper power values also lie inside our 20,000-run intervals. Fisher exact p-values against the paper's x/2000: 1.00, 0.71, 0.43, 0.96.

### The extended run: the zero is a sample, not a law

With 20,000 runs per design (80,000 total), the mass-controlled certificate violated 4 times: 3 in the baseline shared-row design and 1 in the powered shared-row design, all at K = 61, each with a bound of 0.302 to 0.340 against a true 0.30. None of the 40,000 independent-column runs violated. The mechanism is the one the theorem allows for: with shared rows, all columns with the same latent mean (for example all 0.40 columns, 20% of the mass) move together, so a rare low draw makes the whole group certify at once. The observed rate, 4 / 80,000 = 0.005% (95% CI 0.0014–0.0128%), is about a thousand times below the theorem's 5% budget. This does not contradict the paper: at that rate the expected count in 8,000 runs is 0.4, so 0/8000 is the most likely outcome. It does mean "0 violations" should be read as "consistent with a very small rate", not "impossible". Every violating run's count vector is stored in [`data/violating_runs_counts.json`](data/violating_runs_counts.json) and was re-certified independently with the same verdict.

### T6: why it did not run

The paper (S6.1 to S6.2) says the sanitised ledger `global_verdicts.csv` is at companion commit `2ca2b85` and names `github.com/genlayerlabs/prob-bft-paper`. On 5 December 2026 that repository asked for credentials over git (it is not public), and the public research repository at `9ffae92` contains no ledger. Under the pre-registration, T6 is therefore NOT RUN, not a pass. The Table S1 bound values themselves follow from eq. (2) and are reproduced in T5.

## What it certifies on real GenLayer data

Inputs (read only, hashes pinned in `prereg.json`; nothing was re-sent to any network):

* [`research/jury-vs-single/data/seats.jsonl`](../jury-vs-single/data/seats.jsonl): 88 labelled yes/no legal items on studionet, jury seats only.
* [`research/consensus-noise-floor/data/seats.csv`](../consensus-noise-floor/data/seats.csv): 6 prompts on studionet, agree/disagree votes of validator and recheck seats.

Each question is a column; a "yes" (or "agree") vote is a 1. Because these are fixed question sets, not random draws from a workload population, the pre-registered rule is the paper's finite-catalogue form (Corollary E.9): exact intervals at alpha = 0.05 / A, no generator charge. Certified K is the smallest K on the paper's GenLayer grid (5, 7, 11, ... 1537) where at least 90% of the family's questions certify at delta = 0.05.

| Family | Questions (A) | Votes per question (median, range) | Certified K | Unanimous votes a question would need to certify K = 5 |
|---|---|---|---|---|
| consensus-noise-floor, all 6 prompts | 6 | 42 (38–144) | **K = 23** | 27 |
| consensus-noise-floor, copy | 2 | 42 (38–42) | K = 13 | 21 |
| consensus-noise-floor, short | 2 | 41 (39–41) | K = 13 | 21 |
| consensus-noise-floor, long | 2 | 144 (121–144) | K = 5 | 21 |
| jury-vs-single, all 88 items | 88 | 3 (3–12) | underpowered | 39 |
| jury-vs-single, each of rule / clause / nli / merger | 22 | 3 to 4 (3–12) | underpowered | 33 |

Per-question intervals and first certified K are in [`data/real_data_units.csv`](data/real_data_units.csv).

What this means:

* **Noise floor prompts:** a fresh panel of 23 seats drawn from the same studionet seat population would reproduce the measured majority on all six prompts with error at most 5% each (four prompts lean "agree" at 88 to 95%, the two long-answer prompts lean "disagree" at 0 to 1%), with 95% confidence for the six prompts jointly.
* **Labelled legal items:** "underpowered" is a statement about the data, not about GenLayer's accuracy. Each item has 3 to 12 votes. Even a unanimous item needs 33 to 39 votes before its exact interval clears 50% at the required confidence, so no item can certify any K. The same arithmetic applies to five-seat rounds in general: with 5 votes per transaction (as in [`research/validator-accuracy`](../validator-accuracy/)), no single transaction can ever certify, at any K. Not pre-registered; derived from the same function (18 unanimous votes needed even for a single question at 95%).

The practical lesson for GenLayer: this certificate needs tens of votes per question on a calibration set before it says anything, which ordinary five-seat consensus rounds never collect. A calibration campaign would have to re-ask each question of many seats, as the noise-floor study did.

## Limitations

* **Both scripts rest on one reading of the paper.** `verify.py` shares no code with `reproduce.py` and uses different numerical methods, but it implements the same reading of eq. (2) and Theorem 2.1. A shared misreading would pass both. The match to all 12 printed Table 2 values and the 6 deterministic T5 values makes a material misreading unlikely, but Table 2 is a coarse discriminator.
* **Table 2 cannot distinguish every variant.** The mean bound at K = 301 is dominated by the fixed charges xi_E + eps_G, so small differences in interval construction barely move it.
* **T6 not run.** The real-model pilot (Table S1 from the ledger) is untested here.
* **Real-data assumptions are not met in full.** The certificate assumes voters are i.i.d. draws from a fixed law. On studionet the same validators recur across votes and the seat population changes over time. The real-data results are a diagnostic of how the certificate behaves on GenLayer verdicts, not a security claim about Clarke or any other network.
* **Small catalogues.** Six prompts and 88 items are fixed sets. The certified K applies to those questions only; it does not extend to new questions without the generator charge of Theorem 2.1, which at A = 6 would be too large to certify anything.
* **Synthetic design read from text.** The shared-row mechanism (one common uniform with probability rho, otherwise independent uniforms) is taken from S4. Our "Target certified" uses K = 301 only (the table caption); the share at any K is also reported in `summary.json`.

## Strongest counter-argument

"A replication that only reproduces the authors' own synthetic table proves the code matches the paper, not that the method is useful." That is correct, and it is why the real-data section is here. Its finding cuts against easy use of the method: on GenLayer's real verdict data, the certificate is silent unless each calibration question gets dozens of votes, and on the one dataset where it does certify, the voters are not the i.i.d. draws the theorem requires. The replication confirms the mathematics and the implementation; whether GenLayer can run calibration campaigns that meet the sampling design is still an open, practical question.

## Discrepancies with the paper

None outside Monte Carlo noise. The one observation that adds to the paper: its "0 violations" is a correct sample from a small positive rate (4 in 80,000, shared-row designs only), which is fully inside the theorem's guarantee.

## How to reproduce

```
pip install -r requirements.txt
python reproduce.py > data/reproduce_log.txt   # about 1 minute on 2 cores; writes data/*
python verify.py --write   # independent check; exit code 0 only if all 64 checks pass
```

`python reproduce.py --quick` is a smoke test (not used for any number above). Tested with Python 3.13, NumPy 2.5.3, SciPy 1.18.1; re-running gives identical numbers in `data/summary.json` (fixed seeds).

## Files

| File | What it is |
|---|---|
| [`prereg.json`](prereg.json) | Pre-registration (hash-locked) |
| [`src/certificate.py`](src/certificate.py) | The certificate, written from the paper text |
| [`reproduce.py`](reproduce.py) | Runs every pre-registered test and the real-data section |
| [`verify.py`](verify.py) | Independent check, no shared code (rational arithmetic, bisection intervals, full M x A matrices, separate parsers) |
| [`data/summary.json`](data/summary.json) | Every number in this README |
| [`data/crosscheck.json`](data/crosscheck.json) | Result of `verify.py`: 64 / 64 checks pass |
| [`data/mc_per_run.csv.gz`](data/mc_per_run.csv.gz) | Bound at every K for every run (Table 2 and extended) |
| [`data/violating_runs_counts.json`](data/violating_runs_counts.json) | Full count vectors of every violating run |
| [`data/real_data_units.csv`](data/real_data_units.csv) | Per-question counts, intervals, side and first certified K |
| [`data/reproduce_log.txt`](data/reproduce_log.txt) | Console log of the full run |
| [`MANIFEST.json`](MANIFEST.json) | SHA-256 of every file above and of the paper and input datasets |
