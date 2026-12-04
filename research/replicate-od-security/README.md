# Replicating Optimistic Democracy's security claims: what appeals buy when validators share model errors

> **Note for reviewers.** This is a replication, not an attack. I collected what GenLayer's docs and blog say about Optimistic Democracy and recomputed the security arithmetic those statements imply. I then measured the inputs that arithmetic needs on studionet, using 76 transactions from a throw-away key. No adversarial input was sent. Two studionet rounds did not follow the documented majority rule. I sent their details to the team privately rather than publishing them here. If the team sees an error or wants wording changed, I will fix it the same day: open an issue or message me on Telegram (@yoyofx333).

**GenLayer's security story is the jury theorem: several independent, mostly-correct validators beat one, and appeals that add validators push the error rate lower still. Does that arithmetic hold once you plug in how GenLayer's validators actually make mistakes? Partly. The direction holds: a 5-seat jury beats one model, and appeals never make things worse. The size of the gain does not hold, because validators on different model families get the same items wrong. If errors were independent, then at the measured per-seat error rate (19.1%) two appeals would cut the chance that a wrong answer is finalized 35-fold, from 5.1% to 0.14%. At the error correlation measured between seats on jury-vs-single's gold-labelled receipts (ρ = 0.52), the same two appeals cut it only from 17.2% to 14.5% (1.19-fold). Live, on studionet, I appealed 8 accepted results that were wrong against the gold label. A fresh 7-seat appeal committee overturned 1 of the 8. Independence predicts 97% would be overturned, a rate the data rejects (p ≈ 1×10⁻¹⁰). The family-correlated model predicts 23%, which fits (p = 0.85). The documented rules themselves replicated: 5-seat rounds, strict-majority acceptance, leader rotation, and 7-seat fresh appeal committees. The docs' committee sizes after an appeal did not: the docs say 11, and studionet used 17 or 19. The docs also say committees are "always odd", but 8 of the 96 rounds observed had an even committee.**

Date: 4 December 2026 (UTC). Network: GenLayer studionet (`studio.genlayer.com/api`, 20 validators, 12 model families), genlayer-py 0.19.2. Contract: [`contracts/od_probe.py`](contracts/od_probe.py) (passes `genvm-lint check`; the two `os` warnings come from `vote()`, which uses OS randomness on purpose to get independent seats, as [gas-simulator-scenarios](../gas-simulator-scenarios/)' FeeLab does). Every number below is a field in [`data/summary.json`](data/summary.json). [`verify.py`](verify.py) re-derives it with separate code, and `python3 reproduce.py` rebuilds everything from the raw data.

## Key numbers

| What | Value | `data/summary.json` field |
|---|---:|---|
| Per-seat error rate, gold-labelled jury-vs-single receipts (round-bootstrap 95% CI) | **19.1%** (61/320) [12.2%, 25.4%] | `calibration.seat_error`, `uncertainty.seat_error_ci95` |
| Error correlation between two seats of one round (ICC ρ) | **0.52** [0.36, 0.67] | `calibration.icc_all`, `uncertainty.rho_ci95` |
| ...between seats of *different* model families | 0.52 | `calibration.icc_cross_family` |
| Family-difficulty model: shared item effect σ (logit) / LR test vs σ = 0 | 3.66 / χ² = 54.1 | `family_irt.sigma`, `family_irt.lr_stat_vs_sigma0` |
| One model alone, P(wrong) | 19.1% | `headline.single_model_wrong` |
| 5-seat jury, P(wrong final), no appeal: independent / correlated (Beta ρ) / model families (20-validator pool) | 5.1% / **17.2%** / 14.4% | `headline.independent.final_wrong_k0`, `headline.correlated_beta.final_wrong_k0`, `headline.family_mc_pool20_studionet_ladder.final_wrong_k0` |
| ...observed for jury-vs-single's jury (one round, 88 items) | 13.6% (12/88) | `posterior_check_jury_vs_single.observed_jury_wrong` |
| P(wrong final) with 2 appeals: independent / correlated / families | 0.14% / **14.5%** / 12.1% | `headline.*.final_wrong_k2` |
| Fold reduction from 0 to 2 appeals: independent / correlated | **×35.3** / **×1.19** [×1.10, ×1.35 over the ρ CI] | `headline.reduction_k0_to_k2_independent`, `headline.reduction_k0_to_k2_correlated_beta`, `uncertainty.correlated_reduction_k0_k2_at_rho_ci` |
| P(fresh 7-seat appeal overturns a wrong result): independent / families | 97.2% / 22.7% | `headline.p_overturn_given_wrong.*` |
| **Live: appeals of wrong accepted `judge` results that were overturned** | **1 of 8** (Wilson 2%–47%) | `live.judge.appeals_on_wrong` |
| ...binomial p under independence / under the family model | 1.1×10⁻¹⁰ / 0.85 | `live_tests.p_value_if_independent`, `live_tests.p_value_if_family_model_two_sided` |
| Live control: appeals of *right* results that were overturned | 0 of 7 | `live.judge.appeals_on_right` |
| Live committee sizes: first round / first validator appeal / leader appeal / recompute after a successful appeal | 5 (38/38) / 7 (25/25) / 11 (2/2) / 17 or 19 (6) | `live.committee_sizes` |
| Live rounds with an even committee | 8 of 96 | `live.even_committees`, `live.rounds_total` |
| Studionet accepted → finalized, unappealed | 29.2–32.4 s (median 30.0, n = 10) | `live.accepted_to_finalized_s_unappealed` |
| Studionet transactions sent | 76 (39 deploy/writes + 37 appeal sends) of a 100 cap | `live.tx_budget` |

## Documented claim → model → live evidence → verdict

Claims were fetched on 4 Dec 2026 and are paraphrased. Exact sources and short quotes are in [`data/claims.json`](data/claims.json). No GenLayer page I found states a numeric probability that a wrong or dishonest majority survives, or an honest-fraction threshold. The "model" column is the arithmetic the qualitative claims imply under the documented rules. Full text: [`data/claims_table.csv`](data/claims_table.csv).

| # | Documented claim (source) | Model result | Live evidence (studionet) | Verdict |
|---|---|---|---|---|
| C1 | Five validators check each transaction ([genlayer-different](https://docs.genlayer.com/overview/genlayer-different); current [appeal page](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process)) | input | first-round committee 5 in 38/38 transactions | **replicated** |
| C2 | 3 of 5 must confirm; a majority accepts ([blog](https://www.genlayer.com/news/making-ai-on-the-blockchain-safe)) | vote(70): P(attempt accepted) 91.2% | 59/60 normal attempts decided as the strict-majority rule predicts (leader's own vote counted); vote(70) 10/12 accepted | **partially** (one 19-seat round deviated; reported privately) |
| C3 | Leader rotates on disagreement ([how GenLayer works](https://docs.genlayer.com/understand-genlayer-protocol/optimistic-democracy-how-genlayer-works)) | vote(50), 2 rotations funded: P(Undetermined) 4.0% | 5 rotations in 10 vote(50) txs, 0 Undetermined. A rotation swaps out the old leader for a fresh seat (all 5 seats kept in 1/5 rotations). vote(0) with no rotation funded: 2/2 Undetermined | **replicated** |
| C4 | Jury theorem: independent, sufficiently correct judges beat one ([blog](https://www.genlayer.com/news/making-ai-on-the-blockchain-safe)) | one model 19.1% wrong; jury 5.1% if independent, 17.2% at ρ = 0.52, 14.4% with families | jury-vs-single's jury: 13.6% wrong | **partially**: jury < one model, but far closer to one model than independence predicts |
| C5 | Fooling 3 LLMs of 5 is less likely than fooling 1 (blog) | with 20% per-model: 5.8% if independent, 18.1% at ρ = 0.52; with 60% per-model: 68% (worse than one) | none (no adversarial input sent) | **model only**: holds only if each model resists more often than not; correlation erases most of the gain; **not testable** live |
| C6 | Appeals lower the success rate further (blog) | 0 → 2 appeals: ×35 if independent, ×1.19 correlated, 14.4% → 12.1% with families | wrong results overturned by appeal 1/8; right results overturned 0/7 | **partially**: direction holds; size does not |
| C7 | Each appeal round doubles the validators ([concept page](https://docs.genlayer.com/concept/optimistic-democracy), [concept appeals](https://docs.genlayer.com/concept/optimistic-democracy/appeal-process), blog) | doubling vs N+2 ladder, k = 2: 0.047% vs 0.14% independent; 14.42% vs 14.48% correlated | appeal 7 after 5 (25/25), leader appeal 11, recompute 17/19 | **not replicated** (older wording; the current page says N+2) |
| C8 | Appeal committee N+2 fresh; next normal round 11 ([appeal page](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process)) | input | 7 seats 25/25; 33/34 appeal committees disjoint from earlier seats; recompute 17 (2) or 19 (4), not 11 | **partially** |
| C9 | Committee size is always odd ([genlayer-different](https://docs.genlayer.com/overview/genlayer-different)) | model assumes a tie leaves the result standing | 8 of 96 rounds even; a second appeal of the same decision got 6 or 8 seats (the unused rest of the pool) | **not replicated** |
| C10 | Appeals continue until a majority or all validators have participated ([concept page](https://docs.genlayer.com/concept/optimistic-democracy)) | on a 20-validator pool the documented ladder runs short in 4.3% of items (k = 2) | one transaction seated all 20 validators | **partially** (what happens after the pool is used up was not tested) |
| C11 | Finality typically 6–12 minutes ([genlayer-different](https://docs.genlayer.com/overview/genlayer-different)) | not modelled | studionet ≈ 30 s; [consensus-timing](../consensus-timing/) measured 1,800 s on Bradbury | **not replicated as a fixed number** (the current [finality page](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/finality) says it is configuration) |

## Claims I set out to measure, the test for each, and what came out

The measurement plan was fixed before any analysis, in the docstring of [`scripts/run_live.py`](scripts/run_live.py) and in [`data/live/plan.json`](data/live/plan.json): what to send and which quantity each experiment measures. **I wrote the pass thresholds below after the run.** They are not pre-registered in the strict sense, and I say so rather than imply otherwise.

| # | Quantity | Check (command → check name) | Pass threshold | Observed | Pass |
|---|---|---|---|---|---|
| P1 | Seat error and ρ reproduce from raw receipts | `python3 verify.py` → "seat error rate", "error correlation (ICC)" | equal to 1e-12 | 0.1906 / 0.5233 both ways | yes |
| P2 | My parser reproduces jury-vs-single's published 26/40 and 16/175 | `verify.py` → "P(validator wrong \| leader …)" | exact counts | 26/40, 16/175 | yes |
| P3 | Independent-model P(final wrong), k = 0, 1, 2 | `verify.py` (scipy binom, iterative) vs `build.py` (hand sums, recursive) | \|Δ\| ≤ 1e-9 | agree | yes |
| P4 | Correlated P(final wrong), k = 0, 2 | `verify.py` (adaptive quad over Beta pdf) vs build (400 quantile nodes) | \|Δ\| ≤ 2e-3 | 0.17185 / 0.14484 both | yes |
| P5 | Appeals help ≥10× if independent and <1.5× at measured ρ | `verify.py` → "appeals cut …" | both conditions | ×35.3 / ×1.19 | yes |
| P6 | Family model 5-seat error and P(overturn \| wrong) | `verify.py` vectorised simulator vs build's loop simulator | within 3 SE / ±0.03 | 0.1426 vs 0.1443; 0.230 vs 0.227 | yes |
| P7 | Live: a fresh appeal overturns wrong results at a rate inconsistent with independence | `data/summary.json` `live_tests.p_value_if_independent` | p < 0.01 | 1.1×10⁻¹⁰ (1/8 overturned) | yes |
| P8 | Live: the same rate is consistent with the family model | `live_tests.p_value_if_family_model_two_sided` | p > 0.05 | 0.85 | yes |
| P9 | Control: independent-by-construction seats show no correlation effect | `verify.py` → "CONTROL vote50 / vote70" | two-sided binomial p > 0.05 | 10/15 vs 0.658 (p = 1.0); 10/12 vs 0.912 (p = 0.57) | yes |
| P10 | Control: appeals do not overturn right results | `verify.py` → "CONTROL: appeals of RIGHT …" | 0 overturned | 0/7 | yes |
| P11 | Control: the MC engine reproduces the exact engine when correlation is switched off | `summary.json` `mc_vs_exact_independence_control`, `pytest tests/test_data.py` | \|Δ\| < 0.01 | 0.0498 vs 0.0510 (k = 0); 0.0015 vs 0.0014 (k = 2) | yes |
| P12 | Live budget ≤ 100 transactions | `verify.py` → "live transactions sent ≤ 100" | ≤ 100 | 76 | yes |

## Independent cross-check (two ways for every headline number)

[`verify.py`](verify.py) imports nothing from `odsec/`. It recounts from the raw files and recomputes with separately written code. It writes every pair to [`data/crosscheck.json`](data/crosscheck.json) (13 pairs, all agree).

| Headline number | Way 1 (`scripts/build.py` + `odsec/`) | Way 2 (`verify.py`) | Agree |
|---|---|---|---|
| Seat error, ρ | Calibration module, grouped pairs | Plain loops over the raw seat file | yes (exact) |
| Independent P(final wrong) k = 0/1/2, P(overturn) | Hand-written binomial sums, recursive ladder | `scipy.stats.binom`, iterative ladder | yes (1e-9) |
| Correlated P(final wrong) k = 0/2 | 200 equal-mass Beta quantile nodes | Adaptive `scipy.integrate.quad` on the Beta pdf | yes (<1e-5) |
| Family-model jury error, P(overturn \| wrong) | Per-item loop simulator, 20,000 items | Vectorised simulator from the README's description, 60,000 items | yes (within MC error) |
| Live committee sizes, appeal outcomes, tx count | `odsec/live.py` over trimmed receipts | Direct recount from `data/live/tx/*.json` and `runs.jsonl` | yes |
| Live receipts themselves | `scripts/run_live.py` saved each tx at finalization | `scripts/collect.py` re-fetched all 38 from the chain afterwards and the build uses those | n/a (re-read) |

## Uncertainty budget

| Number | n | Interval / spread | Main sources of error |
|---|---|---|---|
| Seat error 19.1% | 320 seats, 93 rounds | 12.2%–25.4% (round bootstrap) | **Item mix**: 88 legal yes/no items from one benchmark, so other tasks will differ. LLM nondeterminism. Studionet's routed models. |
| ρ = 0.52 | 410 seat pairs | 0.36–0.67 | Same; pairs within a round are not independent (bootstrap is by round) |
| Correlated P(final wrong, k = 2) 14.5% | model | 11.2%–16.6% over the ρ CI | Beta shape assumed for item difficulty; documented ladder past 11 assumed |
| Correlated reduction ×1.19 | model | ×1.10–×1.35 over the ρ CI | Same |
| Independent P(final wrong, k = 2) 0.14% | model | 0.008%–0.82% over the seat-error CI | Sensitive to seat error; this is the comparison baseline, not a claim about the network |
| Family P(overturn \| wrong) 22.7% | 3 MC runs × 20,000 items | 22.3%–22.7% | IRT fit on 285 family-item observations; 9 families have one validator each |
| **Live overturn 1/8** | **8 appeals** | **Wilson 2%–47%** | **Small n, said plainly.** The 16 items were chosen *because* jury-vs-single's jury erred on 12 of them, so live seat error (48%) is not representative. The 8 is enough to reject 97%, not to pin the rate. |
| vote(p) controls | 15 and 12 attempts | Wilson intervals in `live.vote_lever` | Small n; `os.urandom(1)[0] % 100` is biased (p = 50 → 58.6%), and the model uses the exact rate |
| Committee sizes, even rounds | 96 rounds, 38 txs | counts | One network (studionet, Studio's Python consensus, 20 equal-stake validators). Bradbury or mainnet may size committees differently. |
| Timing ≈ 30 s | 10 txs | 29.2–32.4 s | Studionet configuration only |

Network flakiness: one appeal send was rejected (`CanNotAppeal`, the window had closed). It is counted in the 76 and analysed as "not appealed". No resend was needed.

## How this differs from existing kit work

I checked overlap with `grep -il "condorcet\|jury theorem\|correlated error\|honest\|appeal"` over every `research/*/README.md`.

| Study | What it did | What this adds |
|---|---|---|
| [jury-vs-single](../jury-vs-single/) | Measured jury vs one model on 88 gold items; found errors shared (65% vs 9%). One round, no appeals. | Uses its receipts as the **calibration input** (reproducing its 26/40 and 16/175 exactly). Carries the correlation through the **whole documented appeal ladder**. Adds **live appeals of known-wrong results**, which that study did not run. |
| [vote-independence](../vote-independence/) | Bradbury/d3 votes are correlated (38% conditional dissent). No truth labels. | Correlation of **errors against gold**, and what it does to the appeal math. |
| [validator-accuracy](../validator-accuracy/) | Latent-class models of 5-seat vote splits, projecting committee size under correlation; "no transaction's correctness was checked". | Correctness *is* checked (gold labels). Models appeals rather than bigger first committees. Tests the prediction live. |
| [committee-capture](../committee-capture/), [mechanism-abm](../mechanism-abm/) | Stake-splitting majority odds; incentive to copy. Honest errors drawn independently. | The honest-error side: the measured correlation, plus the dishonest-fraction grid ([`data/honest_fraction.csv`](data/honest_fraction.csv)). |
| [formal-model](../formal-model/), [appeal-economics](../appeal-economics/), [gas-simulator-scenarios](../gas-simulator-scenarios/) | Protocol states (even committee after a leader-timeout appeal on Bradbury); bonds; fees. Studionet appeal records with 19-seat recompute. | The even committees here come from a **different path**: a second appeal of one decision. The recompute sizes are re-measured (17 and 19). The focus is the probability of a wrong final result, not fees or states. |

Verdict: the correlated-error-through-appeals arithmetic, its live test, and the claim-by-claim replication table are new. The correlation input itself comes from jury-vs-single, and I credit it as such.

## Method

1. **Claims.** I fetched the current docs pages, the older `/concept/` pages that are still served, and the "Making AI on the blockchain safe" blog post with WebFetch. Every quantitative or probabilistic statement went into [`data/claims.json`](data/claims.json).
2. **Calibration** ([`odsec/calibrate.py`](odsec/calibrate.py)). Input: jury-vs-single's per-seat receipts, a byte copy in `data/inputs/` (source SHA-256 in MANIFEST). Superseded and pilot transactions are dropped, the same filter that study used. I computed the seat error, the pairwise intra-class correlation of errors within a round, and a family model: logit P(family f wrong on item i) = α_f + σ·z_i, fitted by marginal maximum likelihood (Gauss–Hermite). Two seats of the same family give the same answer 95% of the time (41/43).
3. **Protocol model** ([`odsec/model.py`](odsec/model.py)). A binary question. The leader proposes its own answer and counts as an agree vote, and a strict majority of the committee accepts. Otherwise up to R leader rotations happen within the committee, then the round is Undetermined. An honest watcher appeals every wrong accepted result (the best case for safety). A fresh appeal committee overturns the result on a strict majority of disagree votes, followed by a recompute in a larger round. A failed appeal ends the process. Dishonest seats always back the wrong answer. Two engines: (a) exact, infinite pool, integrated over a Beta item-difficulty distribution with intra-class correlation ρ (ρ = 0 is the independence assumption); (b) Monte Carlo on the real 20-validator studionet pool with model families, appeal committees excluding used seats, and dishonest validators as a subset. Ladders: current docs (5 → 7 → 11 → 23…, sizes past 11 assumed), doubling (older pages), and studionet as observed (5 → 7 → 19, then the unused remainder).
4. **Live** ([`scripts/run_live.py`](scripts/run_live.py), one throw-away key under role `odsec-1`, written only under an exclusive lock on `keys.json.lock`, never printed; ≤25 requests/min token bucket on every HTTP call; custom User-Agent; resumable with nonce-guarded intents). E1: `vote(50)` ×10 with every accepted decision appealed up to twice (round sizes, rotations, ladder). E2: `vote(70)` ×10 (majority rule, control). E3: `vote(0)` ×2 then a leader appeal. E4: `judge` on 16 jury-vs-single items (the 12 its jury got wrong plus 4 contested ones it got right), each accepted decision appealed once. Receipts were re-fetched after finality by [`scripts/collect.py`](scripts/collect.py) and trimmed into [`data/live/tx/`](data/live/tx/). The full log is [`data/live/run_log.txt`](data/live/run_log.txt).

## Results in brief

- **Shared errors decide the appeal math.** Under independence, a wrong result that reaches an appeal is overturned 97% of the time, so each appeal multiplies safety. With the measured correlation, the hard items that fooled the first committee also fool most of the next one: 23% in the family model, 1/8 live. Two appeals then buy about ×1.2, not ×35 ([`data/model_exact.csv`](data/model_exact.csv), [`data/model_mc.csv`](data/model_mc.csv)).
- **Honest-fraction budgets shrink.** To keep P(wrong final) ≤ 1% with 2 appeals at a 10% seat error rate, independence tolerates 18% dishonest seats, and ρ = 0.1 tolerates 6.7%. At ρ ≥ 0.3, or at the measured 19% error with any ρ ≥ 0.1, 1% is out of reach even with no attacker ([`data/honest_fraction.csv`](data/honest_fraction.csv)).
- **Bigger ladders do not fix correlation.** Doubling vs N+2: 14.42% vs 14.48% wrong-final at the measured ρ.
- **Repeatability.** 11 of 15 live `judge` decisions accepted the same answer as jury-vs-single's run on the same item. The shared errors are stable across runs, not noise.

## Constructive findings (studionet)

1. **The expanded round after a successful validator appeal had 17 or 19 seats, not the 11 the appeal page gives.** The leader appeal did use 11. This matches gas-simulator-scenarios' single 19-seat record.
2. **Even committees.** A decision whose first appeal failed could be appealed again, and the second committee was the unused rest of the 20-validator pool: 6, 7 or 8 seats. 8 of 96 rounds were even, against "always odd".
3. **One appeal committee was not fully fresh.** After a leader rotation, the rotated-out leader was seated on the appeal committee (1 of 34 appeals).
4. **Rotation replaces seats.** In 4 of 5 rotations studionet dropped the old leader and added a fresh validator, instead of picking a new leader from the same five. The model keeps the committee fixed. Either way, the effect on the numbers above is small, because rotations were rare.
5. **Two majority-rule deviations** (one 19-seat round, one even appeal committee) were sent to the team privately.
6. **Contract note for kit authors:** `os.urandom(1)[0] % 100 < p` agrees with probability (number of bytes b in 0–255 with b % 100 < p)/256, not p/100: 58.6% at p = 50. FeeLab uses the same idiom. The analysis here uses the exact rate.

## Limitations and the strongest counter-argument

**The best objection:** "Your correlation comes from 88 hard legal yes/no items with one shared prompt default that biases models toward 'no' (jury-vs-single found 11 of 12 jury errors were false 'no'). Contract authors control prompts and equivalence principles. Validators on mainnet will run more diverse models, and greyboxing is meant to decorrelate them. ρ = 0.52 is a property of that prompt, not of Optimistic Democracy."

**My answer:** partly right. ρ is a property of the task and prompt, and the 95% interval is wide (0.36–0.67). I do not claim mainnet's ρ. The claim the data supports is narrower and holds across the whole grid: **the security gain from appeals is governed by ρ, and it collapses fast.** Even at ρ = 0.1 and a 10% seat error rate, 2 appeals reach 0.55% wrong-final, against 0.002% under independence ([`data/model_exact.csv`](data/model_exact.csv)). So whatever decorrelates errors (prompt design, greyboxing, model diversity) is the lever that makes appeals work, and the docs' arithmetic should state ρ as an assumption. The live 1/8 is small and was drawn on items selected for being hard. It rejects independence on those items. It does not estimate a network-wide rate.

Other limits: one network (studionet: Studio's Python consensus, 20 equal-stake validators, routed models). No adversarial inputs, so C5 is model-only. Appeal-window races (one `CanNotAppeal`). The watcher who appeals every wrong result is an idealisation; real watchers do not know the gold label, which makes the real picture worse, not better. Ladder sizes past 11 are assumed. Item difficulty is modelled as Beta, and a different shape would move the correlated numbers within roughly the ρ-CI band shown.

## Reproduce

```bash
python3 reproduce.py          # offline, about 3 min: build -> pytest (26) -> verify -> MANIFEST -> verify
./run_all.sh                  # same, as a shell script
python3 reproduce.py --live   # re-runs the studionet experiment first (spends <= 95 tx; needs /tmp/glv/bin/python)
```

Raw data, hash-listed in [`MANIFEST.json`](MANIFEST.json) (SHA-256, producer and inputs for every file): `data/inputs/` (jury-vs-single receipts and the published numbers they must reproduce), `data/live/runs.jsonl` and `data/live/tx/` (this study's receipts), `data/claims.json`, `data/items_subset.jsonl`. Monte Carlo seeds are recorded per row in `data/model_mc.csv`.

## Verified vs not verified

**Verified** (by `verify.py` and the tests): every headline number two ways. The jury-vs-single conditionals reproduce exactly. Every live count recounts from the receipts. The controls behave. The transaction budget holds (76 ≤ 100). Tests: `python3 -m pytest` (26 offline). Leak scan: no key material in the folder.

**Not verified:** behaviour on Bradbury, Clarke or Asimov (studionet only). Any adversarial input (C5). What studionet does when the validator pool is exhausted. The cause of the two rule deviations (seen once each). Whether ρ measured on legal yes/no items carries over to other contract tasks. Ladder sizes beyond 11 under the documented rules.

## Data attribution

The 16 live items come from LegalBench (CUAD, ContractNLI, MAUD and the LegalBench rule tasks, all CC BY 4.0), selected and licence-checked in [jury-vs-single](../jury-vs-single/). They are used unchanged.
