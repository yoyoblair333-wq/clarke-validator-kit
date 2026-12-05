# Decorrelated consensus: a stake-exact, correlation-aware committee rule for GenLayer, tested on real gold-labelled receipts

> **Note for reviewers.** This is a mechanism proposal with a prototype, not a vulnerability report. It reads gold-labelled studionet receipts that five earlier kit studies saved, simulates what it cannot measure, and sends 22 studionet transactions from a throw-away key (deterministic arithmetic only; no model or web call). Validators are named only by public studionet addresses. Hypotheses and pass thresholds were fixed in [`data/prereg.json`](data/prereg.json) before any estimate was computed, and **five of the eleven did not pass**. They are reported below as they came out. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The problem.** Optimistic Democracy's safety rests on independent judges, but kit study [replicate-od-security](../replicate-od-security/) measured validator errors that are correlated across model families (ρ = 0.52): two appeals cut wrong finals ×1.19 instead of ×35. **The proposal.** Three pieces that work together. (1) A **correlation ledger** that runs on chain and needs gold labels only for blind canaries: pairwise disagreement counts from ordinary votes, plus canary error rates, give each validator pair's error correlation. (2) **Correlation-repulsive sortition**: a local pivotal draw in that correlation metric, with SHA-256 randomness. It keeps every validator's stake-derived seat probability **exactly** and pushes correlated validators apart. (3) **Correlation-aware sizing**: in exact rational arithmetic, the number of appeals needed to reach P(wrong final) ≤ ε, a flag when ε cannot be reached, and P(result wrong | vote split). **What the data say.** On 1,323 gold-labelled seats in 380 real rounds, decorrelated committees were wrong **as often as random ones**: −0.2% (95% CI −1.1% to +0.4%) on a time split, −0.1% (−2.1% to +2.5%) on a study split. Studionet's error correlation is one shared item-difficulty factor, and the pair-level structure did not replicate out of sample. Three other results held. The rule did no harm. Stake fairness was exact (χ² p = 0.82 linear, 0.70 √stake). In a simulation, it cut the chance that 5 cloned validators capture a 5-seat committee from 3.77% to 0.36% (×10.6), and a best-of-100 seed grind from 98% to 30%. The sizing part gives a hard result at the correlation measured here: **no number of N+2 appeals reaches 1%**. A unanimous 5-0 round is still wrong 20.6% of the time, against 0.9% if errors were independent. Studionet computed all 20 outputs byte-identically to the offline code.

Date: 5 December 2026 (UTC). Author and inventor: Blair White (3books / ForeignRiches Capital, Clarke validator operator). Network: GenLayer studionet (chain 61999). Contract: [`contracts/decorr_consensus.py`](contracts/decorr_consensus.py), deployed at [`0xDc09De7DEb214aC6e55846F8D3F3Dc3e1ff95486`](https://explorer-studio.genlayer.com/address/0xDc09De7DEb214aC6e55846F8D3F3Dc3e1ff95486), passes `genvm-lint` ([`data/genvm_lint.txt`](data/genvm_lint.txt)). Pre-registration: `2026-12-05T00:09Z`; first transaction `00:18:00Z`. Theory: [`THEORY.md`](THEORY.md). Prior art: [`data/prior_art.md`](data/prior_art.md). Invention disclosure (draft): [an invention disclosure (kept private)](invention disclosure (private)). One page for decision makers: [`EXECUTIVE.md`](EXECUTIVE.md). Every number is in [`data/summary.json`](data/summary.json). [`verify.py`](verify.py) independently re-derives them (31 of 31 checks agree, [`data/verify_report.json`](data/verify_report.json)). One command: `python3 reproduce.py`.

## Claims table (pre-registered)

| # | Claim | Pre-set pass rule | Observed | n | Verdict |
|---|---|---|---|---|---|
| H1 | Gold-free pair correlation tracks gold pair correlation | Spearman ≥ 0.5 and pooled \|Δ\| ≤ 0.10 | Spearman **0.20**; pooled φ 0.655 vs 0.703 (Δ 0.048) | 186 pairs, 92 canary rounds | **not met** |
| H2 | Pair correlation structure is stable out of sample | Spearman > 0, p < 0.05, both splits | time −0.00 (p 0.50); study 0.12 (p 0.20) | 48 / 54 pairs | **not met** |
| H3 | Decorrelated committees are wrong less often than random ones, real held-out receipts, n = 3 | ≥ 10% reduction, CI > 0, both splits | time **−0.2%** [−1.1%, +0.4%]; study **−0.1%** [−2.1%, +2.5%] | 32 / 24 items | **not met** |
| H3c | Control: same draw with shuffled correlations equals random | CI includes 0 | yes, both splits | same | met |
| H4 | Correlation-aware posterior beats the independence posterior | log-loss gain CI > 0, both splits | study: gain **0.58** [0.33, 0.88]; time: 0.045 [−0.065, 0.199] | 123 / 175 rounds | **not met** (met in one split) |
| H5 | No harm when errors are independent | \|Δ\| ≤ 3% or ≤ 3 SE | +0.78% (Δ 0.0009, SE 0.0010) | 200,000 simulated items | met |
| H6 | ≥ 20% gain with family-block correlation (latent 0.8 within / 0.1 between) | ≥ 20% | **8.9%** (SE 0.5 points) | 200,000 | **not met** |
| H7 | Stake fairness: seat frequencies match π (Bradbury 48-validator stakes) | χ² p > 0.01, linear and √stake | p = 0.82 / 0.70 | 20,000 draws each | met |
| H8 | Capture by 5 clones in a pool of 25, 5 seats | ≤ 0.5 × random | **0.36%** vs 3.77% (×0.094) | 20,000 draws | met |
| H9 | Faking anti-correlation buys co-seating | lift ≤ 1.2× | 1.15× (largest lift of any pair 1.25×) | 20,000 draws | met |
| H10 | On chain = offline | byte-identical | **20 of 20** outputs, incl. a repeated estimate | 22 transactions | met |
| H11 | Appeals needed for P(wrong final) ≤ 1% at the measured correlation | descriptive | **unreachable** (random and decorrelated); 27.3% → 20.0% after 12 appeals | model | — |

Machine-readable: [`data/claims.csv`](data/claims.csv); full outputs: [`data/results.json`](data/results.json).

## Key numbers, each computed two ways

"Producer" is [`decor/`](decor/). "Verifier" is [`verify.py`](verify.py), which imports nothing from `decor/`. It re-reads the raw inputs with its own parser and re-implements each method: the estimator in floating point, the pivotal draw from the written specification, the sizing by numerical integration over the Beta density (the producer uses exact fractions), the posterior with scipy's beta function, and the simulations with fresh code and different seeds.

| What | Value | `summary.json` field | Second way |
|---|---:|---|---|
| Gold-labelled seats / rounds / validators | 1,323 / 380 / 20 | `data.seats`, `data.rounds`, `data.validators` | verifier recount: same |
| Error correlation (pair ICC), jury-vs-single rounds / all rounds | 0.449 / 0.746 | `correlation.icc_jvs`, `correlation.icc_all` | verifier: identical to 1e-12 |
| H3 P(majority wrong), random 3-of-pool, time / study split | 0.3396 / 0.4859 | `H3.S_time_n3.p_wrong_stock`, `H3.S_study_n3.p_wrong_stock` | verifier, own enumeration: identical to 1e-9 |
| H3 P(majority wrong), decorrelated | 0.3403 / 0.4862 | `H3.*_n3.p_wrong_decor` | verifier, own pivotal draw (first 400 of 2,000 seeds): within 0.01 |
| H4 log-loss, correlated / independence posterior, study split | 0.637 / 1.217 | `H4.S_study.logloss_*` | verifier (scipy betaln): within 1e-4 |
| H11 P(wrong final), measured e = 0.282, ρ = 0.651: 0 / 2 / 8 appeals | 27.3% / 22.2% / 20.3% | `H11.stock_p_wrong_final` | verifier (quadrature): within 1e-6 |
| H8 capture, random / decorrelated | 3.77% / 0.36% | `H8.p_capture_stock_exact`, `H8.p_capture_decor` | verifier: hypergeometric exact; fresh simulation within 0.006 |
| H7 fairness | p 0.82 / 0.70 | `H7.linear.p`, `H7.sqrt.p` | verifier, own draws on another correlation matrix: p > 0.01 both |
| On-chain outputs identical | 20 / 20 | `H10.identical`, `H10.total` | verifier, recounted from raw receipts: 20 / 20 |

## How it works

```
 ordinary receipts ──► pair counters (n_ab, d_ab) ─┐          (no gold label)
 blind canaries   ──► per-validator (c_a, w_a) ───┼─► e_a, φ_ab (integer ppm, shrunk)   ── correlation ledger
                                                   │
 stake table ─► π_i (∝ stake or √stake, Σ = n) ───┼─► local pivotal draw, partner = most-correlated     ── selection
 beacon seed ─► SHA-256(seed‖step‖tag) ───────────┘     → committee, mean φ, Kish N_eff
                                                   
 (ē_S, φ̄_S, n0, ε) ─► exact Beta-binomial ─► appeals needed or "unreachable"; P(wrong | a–d split)   ── sizing
```

- **Ledger.** For binary answers, "a and b answered differently" holds exactly when "exactly one of them is wrong". So the disagreement rate D_ab = e_a + e_b − 2·P(both wrong), and P(both wrong) follows from votes plus canary error rates ([THEORY.md](THEORY.md) §2). The identity is asserted on all 1,837 co-seated pairs in the data.
- **Selection.** At each step, take a hash-chosen undecided validator and its most-correlated undecided partner, and apply the Deville–Tillé pivotal update. Each validator's inclusion probability is a martingale, so it is preserved **exactly**, whatever the correlation estimates are ([THEORY.md](THEORY.md) Theorem 1). `tests/test_core.py` enumerates every branch for small pools and checks equality as fractions.
- **Sizing.** P(wrong final) after k appeals is a polynomial in the item's error probability, so its Beta mixture is a ratio of rising factorials. That gives exact fractions in GenVM, with no floats in calldata.

## Results in plain language

1. **Selection does not reduce honest errors on today's studionet.** Errors there share one item-difficulty factor. When an item is hard, almost every model gets it wrong. Choosing *which* validators sit together cannot remove a factor they all share. The pair-level differences measured on one half of the data did not carry over to the other half (H2). The decorrelated draw then matched random selection to within a fraction of a percent (H3), and so did the shuffled control. The kit had already found cross-family and same-family correlation to be about equal, so this was the pre-registered expectation.
2. **It costs nothing when it cannot help, and it is fair by construction.** With independent errors the difference was +0.8% (within 1 SE). Seat frequencies on Bradbury's real stake table matched both linear and √stake targets.
3. **It helps where correlation is concentrated.** When some validators run the same model (clones, copy-the-leader seats, one operator's sybils), the ledger shows them as highly correlated (estimated φ 0.86 to 0.89 after 3,000 receipts). The draw then rarely seats three of them together: 0.36% against 3.77%. Grinding seeds helps an attacker much less: best of 100 seeds, 30% against 98% (1 − (1 − p)^100 from the per-draw rates). With only 300 receipts the effect shrinks to ×0.41 to ×0.52, because the estimates are still shrunk toward the pool average ([`summary.json`](data/summary.json) `H8_sensitivity`). With heterogeneous family correlation the gain was 8.9%, below the pre-registered 20%. The gain rises with the share of correlation that varies by pair, from 0% to 9% ([`summary.json`](data/summary.json) `H6_curve`).
4. **The sizing part says what appeals can and cannot buy.** At the correlation measured on all 380 rounds (e = 0.282, ρ = 0.651), P(wrong final) goes from 27.3% with no appeal to 20.0% after 12 appeals. 1%, 5% and 10% are all unreachable. On the jury-vs-single legal items alone (e = 0.221, ρ = 0.449), it goes from 19.4% to 9.5%, and 10% takes 7 appeals. The chance that an appeal overturns a still-wrong result is about 13% at the measured correlation, against about 90% if errors were independent at the same seat error rate. Appeal bonds priced for the second number overstate the security that appeals buy ([THEORY.md](THEORY.md) §1).
5. **The vote split carries information that independence math throws away.** At the measured correlation, a 5-0 round is wrong with probability 0.206 and a 3-2 round with probability 0.474. On held-out jury-vs-single receipts, the correlation-aware posterior had half the log-loss of the independence posterior (0.64 vs 1.22). On the time split the gain was not significant, and its Brier score was slightly worse (0.129 vs 0.120). Calibration therefore depends on the task mix.

## How this differs from existing work

Full search and citations: [`data/prior_art.md`](data/prior_art.md). In short:

| Existing | What it already does | What this adds |
|---|---|---|
| Kohli (arXiv 2605.29800); Hossain et al. (2609.22512); Kim et al. (ICML 2025) | Measure LLM error correlation and Kish n_eff for judge panels | A **mechanism**: estimates on chain without gold labels (except canaries), selection, sizing |
| He & Yu, Semantic Quorum Assurance (2606.08021) and Epistemic BFT (2607.16109) | Correlation-bounded greedy quorum selection for AI validators; tail-budget quorum thresholds | **Stake-exact randomized** selection: seat shares cannot be gamed through the estimates. A gold-free ledger. Appeal sizing in exact rational arithmetic inside a consensus VM. A test on real consensus receipts |
| Deville–Tillé / Grafström local pivotal method | Spread samples with exact inclusion probabilities | Used unchanged. The new parts are the metric (validator error correlation), the hash-only randomness and the use as a consensus rule |
| Flanigan et al. (Nature 2021) | Fair panel selection with quotas | Panels shaped by measured correlation instead of declared quotas |
| Kleros, UMA, Chainlink OCR, Bittensor, Ethereum, GenLayer docs | Stake-weighted or uniform committees; fixed appeal growth | None measures error correlation or sizes appeals from it |
| Kit: [replicate-od-security](../replicate-od-security/), [ai-monoculture](../ai-monoculture/), [peer-prediction-scoring](../peer-prediction-scoring/), [receipts-atlas](../receipts-atlas/), [independent-execution](../independent-execution/), [pq-committee-vrf](../pq-committee-vrf/) | Measured the correlation problem; counted diversity; built the gold-labelled vote table; blind canaries; a hash-only beacon | Turns those measurements into a committee and appeal rule; reuses their data as inputs (credited in [`data/inputs/SOURCES.json`](data/inputs/SOURCES.json)) |

**Overlap verdict.** The selection algorithm, the disagreement identity, n_eff and the correlated jury theorem all exist already. Diversity-aware AI quorums exist too (He & Yu). New here is the combination: a gold-free on-chain correlation ledger, stake-exact correlation-repulsive sortition with hash-only randomness, and exact-rational appeal sizing with an "unreachable" verdict inside GenVM, evaluated on real consensus receipts. No kit study proposes a selection rule or an appeal-sizing rule.

## Method

1. **Data** ([`decor/data.py`](decor/data.py)). The gold-labelled vote table of [peer-prediction-scoring](../peer-prediction-scoring/) covers 339 rounds from jury-vs-single, judge-bias-replication, prediction-market-resolution and multilingual-consensus. To it are added all yes/no seats of the 16 live `judge` transactions of [replicate-od-security](../replicate-od-security/), including their 7-seat appeal and 17/19-seat recompute rounds. A seat's error is 1 if its answer is wrong against gold. Byte copies of the inputs, with their SHA-256 hashes, are in [`data/inputs/`](data/inputs/).
2. **Splits** (pre-registered). By time: the earliest 50% of rounds against the rest. By study: jbr, pmr and mlc against jvs and odsec. Correlations are estimated on the train half only. Committees are scored on the held-out half.
3. **Real counterfactual** (H3). For each held-out content item answered by ≥ 5 distinct validators (≥ 7 for n = 5), the expected P(majority wrong) is computed for random selection by full enumeration, and for the decorrelated draw and the shuffled control by 2,000 hash-seeded draws each. Items are bootstrapped with paired resampling.
4. **Simulations** (H5, H6, H8, H9). Latent-Gaussian errors with a shared and a family factor. Correlations are re-estimated gold-free from 3,000 simulated receipts with 25% canaries before any committee is drawn.
5. **Live** ([`decor/live.py`](decor/live.py)). One throw-away key under role `decorr`, written only under an exclusive lock on `keys.json.lock` and never printed. Every request is spaced at least 2.6 s apart (fewer than 25 per minute) and carries a custom User-Agent. The run is resumable and capped at 40 transactions (pre-registered cap 80). The transactions were: deploy, post the SHA-256-pinned ledger, estimate, 10 committee draws, 6 sizing vectors, 2 posteriors, and a repeat estimate. All 22 ended `MAJORITY_AGREE`. Raw receipts are in [`data/live/`](data/live/).

## Limitations and the strongest counter-argument

**Strongest counter-argument:** "On the only real data you have, the selection rule did nothing. The clone result is a simulation in which clones agree perfectly, which is the easiest case to detect. An attacker who knows the rule will add deliberate noise. And the gold-free estimator barely tracked the gold one (Spearman 0.20)."

**Answer:** The first and third points are correct and are the main findings. They are not hidden. On studionet today, decorrelated selection should not be sold as a fix for honest correlated errors; nothing in this data supports that. The clone case is simulated, but the property it relies on holds exactly in mathematics: seat shares cannot change. An attacker who adds noise to look independent has to vote against its own clones, and on canaries that means being wrong. The faked-diversity test (H9) shows such a pair gains at most ×1.15 in co-seating, not seat share. The sizing and posterior parts do not depend on selection working. They make the measured correlation visible on chain, and that is where today's value lies: 1% is not reachable by adding appeals at this correlation, and a unanimous verdict is not 99% safe.

Other limits:

- **Small real sample:** 32 and 24 held-out items with large enough pools, and 20 validators. Most pair correlations rest on fewer than 15 co-seatings.
- **Selection of hard items:** the replicate-od-security items were picked because a jury failed on them, which inflates their error rate and correlation.
- **Task-mix inflation:** the pooled ρ = 0.65 includes between-task difficulty (prediction markets 57% seat error, judge-bias 0.3%). The jvs-only reference (0.45) is shown next to it.
- **Unanswered seats:** idle seats (cancelled at early quorum) have no answer and are missing from pair counts. Kit study receipts-atlas found that this missingness is not random.
- **Model simplifications:** the Beta-binomial treats a committee as exchangeable with its mean correlation. A successful appeal is treated as final-right, which is optimistic and makes the "unreachable" verdict conservative.
- **Network:** studionet only; no Bradbury, Clarke or mainnet behaviour. The H6 pre-registration said "within-family φ 0.8"; it was implemented as latent correlation 0.8 (binary φ ≈ 0.16 overall), and this is stated in `H6.note`.

## Verified vs not verified

**Verified:**
- Every headline number, two ways ([`verify.py`](verify.py), 31 of 31 checks).
- Exact marginal preservation, by full branch enumeration (`pytest`, 24 tests).
- The contract embeds `decor/core.py` verbatim and returns the offline outputs in GenVM direct mode and on studionet (20 of 20).
- `genvm-lint` passes. Leak scan: 0 hits against every key in `keys.json`, 150 keys checked over 95 files ([`data/leak_scan.json`](data/leak_scan.json)).
- SHA-256 of every file is in [`MANIFEST.json`](MANIFEST.json).

**Not verified:**
- Any benefit of decorrelated selection for honest errors on real data (H3 failed).
- The stability of pair correlations (H2 failed).
- Clone capture with real clones on a live network.
- Behaviour under adaptive adversaries beyond the H9 test.
- Any gas or fee advantage. Studionet charges a flat fee, as kit study pq-committee-vrf noted.
- Bradbury, Clarke or mainnet.

## Reproduce

```bash
python3 reproduce.py              # offline, ~70 s: build -> evaluate -> contract -> plan -> compare -> summary -> pytest -> verify -> leak scan -> MANIFEST
python3 reproduce.py --snapshot   # re-copy inputs from the sibling kit studies first
python3 reproduce.py --live       # also re-run the studionet transactions (needs /tmp/glv/bin/python; <= 40 tx)
```

## Data attribution

The gold labels come from the cited kit studies. The jury-vs-single and replicate-od-security items are from LegalBench (CC BY 4.0), as licence-checked there. Judge-bias cases were written for that study. Prediction-market and multilingual items are as documented in their own folders.
