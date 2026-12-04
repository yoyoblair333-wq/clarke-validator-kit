# Can a peer-prediction score rank GenLayer validators without gold labels? Tested on 795 studionet votes, then computed on GenLayer

> **Note for reviewers.** This is a measurement study on studionet (chain 61999), GenLayer's hosted development network. It reuses votes that four earlier kit studies already saved, scores the 20 studionet validators (GenLayer's own test configuration, named here only by public address) and sends 4 new studionet transactions. No validator was run maliciously: the "lazy" validators are synthetic seats added offline. No dollar values appear anywhere. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: a peer-prediction score judges a validator only by how its votes co-vary with other validators' votes on the same transactions. It never needs the right answer. Could such a score rank GenLayer validators the way gold-label accuracy does, and catch an "always agree" validator that majority-agreement scoring rewards? I pre-registered three claims and tested them on 339 gold-labelled consensus rounds (795 validator votes). Answer: not on this much data. (C1) The Correlated Agreement score tracked gold accuracy across the 15 validators with at least 30 scored rounds (Spearman 0.50), just under the pre-registered 0.5. The 95% interval runs from −0.31 to 0.67, and the sign flips when the prediction-market rounds are left out. (C2) The score gives an always-agree validator exactly zero by construction, and on the full data every one of the 15 real validators scored above it. But the three synthetic lazy seats took the three lowest scores in only 4% of resamples, against a pre-registered 95%. (C3) GenLayer itself computed the scores: an Intelligent Contract recomputed every score on chain from a hash-pinned matrix in exact integer arithmetic. Two separate runs returned bytes identical to the offline computation (23 of 23 seats). One finding was not expected: on these data an always-agree validator would have had higher gold accuracy (80.2%) than 10 of the 15 real validators. Dissent was right less than half the time (49 of 107 reject votes).**

Date: December 4, 2026 (UTC). Pre-registration: [`data/prereg.json`](data/prereg.json), written 23:23:32 UTC, before any score was computed (SHA-256 `c478a87e…`). Live run: 23:30 to 23:31 UTC. Contract: [`contracts/peer_scores.py`](contracts/peer_scores.py), deployed at [`0x42cFefd97b1a939314fbFC5eB147000D480Bd003`](https://explorer-studio.genlayer.com/address/0x42cFefd97b1a939314fbFC5eB147000D480Bd003). Code: [`pps/`](pps/). Independent verifier: [`verify.py`](verify.py). Data: [`data/`](data/). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) (39, offline). One command: `python reproduce.py`. Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Claims table

Every claim below was fixed in [`data/prereg.json`](data/prereg.json) before analysis. "Verdict" applies the pre-registered threshold to the pre-registered statistic, with nothing adjusted after the fact.

| Claim | Pre-registered test | Result | 95% CI / n | Verdict |
|---|---|---|---|---|
| **C1** peer score ranks like gold accuracy | Spearman(CA score, gold accuracy) ≥ 0.5, validators with ≥ 30 scored rounds | **0.496** | [−0.31, 0.67], item bootstrap, 2,000 resamples; n = 15 validators | **Not met** (by 0.004, and the interval is wide) |
| **C2** lazy seats rank last | always-agree, constant-YES and random seats take the 3 lowest CA scores in ≥ 95% of resamples | **4.0%** (40 of 1,000) | Wilson [3.0%, 5.4%]; pool 15 real + 3 synthetic | **Not met** |
| C2b contrast: majority scoring rewards always-agree | always-agree ranks in the top half under majority-agreement scoring | rank 9 of 18 from the bottom (93% agreement; real range 89% to 98%) | top half in 30.3% of resamples | **Not met** (it sits at the median, not above it) |
| **C3** on-chain = offline | contract's scores byte-identical to the offline integer computation on the same SHA-256-pinned matrix | **23 of 23 seats identical, 2 of 2 compute runs** | both runs `MAJORITY_AGREE`, round 1 | **Met** |
| Null (a): shuffled gold labels | median \|ρ\| < 0.2 over 1,000 within-source permutations | 0.207 | 48.7% of permutations below 0.2 | **Not met** (by 0.007) |
| Null (b): shuffled identities | median \|ρ\| < 0.2 over 1,000 permutations | 0.173 | 56.4% below 0.2 | Met |

The failed label null does not mean anything leaked. It shows that with 15 validators a chance Spearman correlation of about ±0.2 is ordinary. The observed 0.496 sits at the 93rd percentile of the shuffled-label distribution, a one-sided permutation p of about 0.07 (`nulls.observed_rho_percentile_in_label_null`).

## Key numbers, each computed two ways

"Producer" is [`pps/`](pps/): votes from the receipts atlas, exact fractions. "Verifier" is [`verify.py`](verify.py), which imports nothing from `pps/`. It rebuilds the matrix from the raw receipts with its own parser and scores it with its own numpy code. It reads prediction-market leader outputs with a byte regex instead of the GenLayer decoder. It found the same 795 votes cell by cell and agrees on all 47 checks ([`data/verify_report.json`](data/verify_report.json)).

| What | Number | `summary.json` field | Second way |
|---|---:|---|---|
| Gold-labelled consensus rounds with at least one vote / validator votes / validators | **339 / 795 / 20** | `data.items`, `data.reports`, `data.validators` | verifier, from raw receipts: same |
| Rounds where validators split (pre-check, stop rule < 15) | **55** (jury-vs-single 22, prediction-market 32, judge-bias 1, multilingual 0) | `data.split_items`, [`data/precheck.json`](data/precheck.json) | verifier: 55 |
| Reject votes / reject votes that were right | **107 / 49** (45.8%, Wilson [36.7%, 55.2%]) | `data.reject_votes`, `data.vote_accuracy_reject_votes` | verifier: 107 |
| All votes right (vote matches whether the leader's proposal was right) | 619 of 795 = 77.9% [74.9%, 80.6%] | `data.vote_accuracy_all` | verifier: 619 / 795 |
| Leader proposals right / abstain or invalid | 272 / 45 of 339 | `data.proposals_correct`, `data.abstain_or_invalid_proposals` | verifier: same |
| Validators with ≥ 30 scored rounds (eligible) | **15** (each has 4 to 8 reject votes) | `C1.eligible_validators` | verifier: same 15 |
| **C1** Spearman(CA, gold accuracy) | **0.496** [−0.31, 0.67] | `C1.spearman_ca_vs_gold` | verifier (numpy): 0.496 |
| ...with DMI instead of CA (coded separately) | 0.29 [−0.54, 0.53] (500 resamples) | `C1.spearman_dmi_vs_gold` | (DMI is offline only) |
| ...majority agreement instead of a peer score | 0.20 | `C1.spearman_majority_vs_gold` | |
| ...CA against source-adjusted accuracy | 0.58 | `C1.spearman_ca_vs_source_adjusted_gold` | |
| CA score, always-agree seat | **0 exactly** (ppm) | `C2.full_data_ca_ppm` | on chain: 0, twice; verifier: 0 |
| CA score, random / constant-YES seat | −5,136 / 10,339 ppm | same | on chain: same |
| CA score range, the 15 eligible real validators | **7,749 to 153,025 ppm** (all above zero) | `C2.eligible_real_ca_ppm_range` | on chain: same |
| Resamples where each lazy seat is below every eligible validator: always-agree / constant-YES / random | 9.1% / 6.5% / 11.8% | `C2.share_resamples_probe_below_every_real` | |
| Always-agree, median rank from the bottom (of 18) | 4 (95% of resamples: 1 to 8) | `C2.median_rank_from_bottom` | |
| **Gold accuracy an always-agree seat would have had** | **272 of 339 = 80.2%**; 10 of 15 real validators lower (real range 66.0% to 89.5%) | `C2.probe_gold_accuracy` | |
| **C3** on-chain scores identical to offline | **23 of 23 seats, 2 of 2 runs**; scores SHA-256 `a869b584…` both runs | `C3.computations` | verifier, from the raw receipts in `data/live/`: identical |
| Studionet transactions | **4** (deploy, post matrix, compute, repeat compute; budget 10) | `C3.transactions_sent` | verifier: 4 |

## In plain language

GenLayer pays validators for agreeing with the outcome. A validator that skips the work and always votes "agree" is usually on the winning side, so a reward rule based on agreement pays it too. Peer prediction comes from the economics literature on paying people whose answers cannot be checked. It asks a different question: did your vote carry information about the other voters' votes, beyond what chance agreement would give? A validator that always says "agree" carries none. Under the Correlated Agreement rule its score is zero, and that holds by algebra, not just on average (proof in the tests). An honest validator that rejects bad proposals at the same moments its peers do scores above zero.

The idea works on paper, and on the full data it even worked in practice: all 15 validators with enough rounds scored above the always-agree seat. It is not yet reliable. The information is carried by the rounds where someone rejected, and each validator had only 4 to 8 of those. Resampling the rounds moves several real validators below zero often enough that the lazy seats were reliably at the bottom only 4% of the time. The ranking against gold accuracy (0.50) is driven by one source. The prediction-market rounds where a leader proposed "UNKNOWN" count as wrong proposals, so rejecting them is both "correct" and correlated with peers. Without those rounds the correlation turns negative.

One finding is about GenLayer, not the scoring rule. On these 339 rounds the leader was usually right, and a validator that rejected was right only 46% of the time. An always-agree validator would have had better gold accuracy than two thirds of the real validators. Catching "always agree" is still worth doing: a validator that never checks adds nothing when the leader is wrong. But gold accuracy will not catch it either. Peer prediction measures information, not accuracy, and that is the property needed here.

## How this differs from existing kit work

I read the README of every study under `research/` and searched the kit for "peer prediction", "correlated agreement" and "DMI". No study computes a peer-prediction score. The closest are below.

| Kit item | What it does | Overlap / difference |
|---|---|---|
| [independent-execution](../independent-execution/) | Blind web canaries: a contract that proposes a decoy on a secret half of transactions; 358 of 358 canary seats caught; offline copy-the-leader replay flagged 20 of 20 | **Same threat (lazy always-agree), different mechanism.** Canaries change the contract and catch a copier with one canary seat. Peer prediction needs no protocol change and only reads votes, but this study shows it cannot yet separate a copier reliably on ~40 votes per validator. The two are complementary: canaries for detection, a peer score for pay |
| [canary-transactions](../canary-transactions/) | Canary design; cites Kleros's proposal of peer-prediction scoring for lazy jurors | Cites the idea; this study measures it on GenLayer votes |
| [jury-vs-single](../jury-vs-single/), [judge-bias-replication](../judge-bias-replication/), [multilingual-consensus](../multilingual-consensus/), [prediction-market-resolution](../prediction-market-resolution/) | Gold-labelled benchmarks of the jury | **Input overlap, stated first:** their saved receipts are this study's data (read at kit commit `b1dfce6`, not modified). None scores individual validators against peers |
| [receipts-atlas](../receipts-atlas/) | Unified decoder of every kit receipt; a contract certifies statistical claims (LLM judges the wording) | Its seat table is the producer's source of votes. Its contract re-checks a claim; this contract computes the statistic itself, with no model call, and the result must be byte-identical |
| [vote-independence](../vote-independence/), [validator-accuracy](../validator-accuracy/), [validator-reliability](../validator-reliability/) | Correlated votes, latent-class models of vote splits, timeout scores on Bradbury; no gold labels | Neither scores a validator by peer prediction nor checks a vote-only score against gold labels |
| [token-verification-benchmark](../token-verification-benchmark/) | Gold-labelled token claims | Counted in the pre-check (74 rounds, 3 split) but **excluded**: its saved receipts carry no seat addresses (0 of 370), so votes cannot be attributed to validators |

Verdict: new question and new mechanism; the inputs overlap with five studies and the threat model with independent-execution. Both overlaps are stated above.

## 1. Data

**Items and reports.** An item is one consensus round of a gold-labelled transaction. Every round of a rotated transaction is its own item, because it has its own leader proposal. A report is a validator-role seat's vote: agree = 1, disagree = 0. Idle seats (cancelled at quorum), timeouts and the leader's check of its own output are not reports. Votes are used rather than answers because a vote is what a GenLayer validator actually publishes. With three-way labels (YES / NO / UNKNOWN) a disagree vote does not say which other answer the validator had, but the vote itself is always observed.

**Gold.** A proposal is right if the leader's label equals the study's gold label. A vote is right if it endorses a right proposal or rejects a wrong one. Abstain and invalid proposals (UNKNOWN, UNCLEAR, INVALID_OUTPUT, ...) count as wrong, as pre-registered; dropping them is a sensitivity (section 4).

| Source | Rounds | Split rounds | Proposals right | Gold |
|---|---:|---:|---:|---|
| jury-vs-single (LegalBench, CC BY 4.0) | 97 | 22 | 79 | expert yes/no labels |
| judge-bias-replication | 97 | 1 | 96 | the party that is right under the stated rule |
| multilingual-consensus (clear cases only) | 62 | 0 | 62 | the expected verdict; the two borderline cases have no gold and are excluded |
| prediction-market-resolution | 83 | 32 | 35 | the market's expected resolution; 43 proposals were abstain or invalid |

**Where the data come from.** [`pps/snapshot.py`](pps/snapshot.py) copies every input into [`data/inputs/`](data/inputs/). The four studies come from the kit's git objects at commit `b1dfce6`. The receipts atlas was not committed then, so its tables come from the working tree. Everything is pinned in [`data/inputs/SHA256SUMS`](data/inputs/SHA256SUMS) (440 files). After that step nothing reads outside this folder. Matrices: [`data/items.csv`](data/items.csv), [`data/reports.csv`](data/reports.csv), [`data/validators.csv`](data/validators.csv).

## 2. Scores

* **Correlated Agreement (CA)**, Shnayder, Agarwal, Frongillo and Parkes, "Informed Truthfulness in Multi-Task Peer Prediction" (EC 2016). I use the deterministic expected-penalty form. Δ(x,y) = P(x,y) − P(x)P(y) is estimated over all ordered pairs of real votes on one item, and S(x,y) = 1 if Δ > 0. On these data S is the identity (`data.ca_delta`). For validator *i*, item *t* and peer *j*: S(rᵢ, rⱼ) − Σ S(x,y) fᵢ⁻ᵗ(x) fⱼ⁻ᵗ(y), where f⁻ᵗ is the agent's vote frequency over its other items. The score is the mean over all its (item, peer) pairs. [`pps/ca.py`](pps/ca.py) computes it in exact fractions and in floats (tests assert agreement to 10⁻¹²). A constant voter scores exactly 0 whenever it votes on every item its peers vote on. Summed over a peer's items, the bonus and the leave-one-out penalty cancel (`test_constant_reporter_on_every_item_scores_exactly_zero`).
* **DMI**, Kong, "Dominantly Truthful Multi-task Peer Prediction with a Constant Number of Tasks" (SODA 2020), coded separately in [`pps/dmi.py`](pps/dmi.py). For each pair of validators sharing ≥ 4 items, it splits the shared items into two halves and scores det(M_A)·det(M_B)/(|A|²|B|²). Most pairs share few rounds and at most one rejection, so most determinants are 0. DMI is reported but is too sparse here to rank anyone (C1 with DMI: 0.29).
* **Majority agreement**: the share of a validator's votes that match the round majority, with the leader counted as an endorse. This is the baseline that rewards always-agree in principle.
* **Synthetic seats**, added offline into every item and scored against real peers only. They are never anyone's peer, so they cannot move real scores (`sensitivities`: 0 ppm difference). *Always-agree* endorses everything. *Constant-YES* answers the affirmative label every time, so it endorses exactly when the leader said yes. *Random* endorses with probability ½, seeded.
* **Recent context.** Qiu, Carroll and Allen (arXiv 2601.20299) use peer prediction to evaluate and train LLMs without ground-truth labels, scoring answers by how well they predict one another. This study asks a narrower operational question for GenLayer validators, using only their public votes.

## 3. GenLayer computes the scores

[`contracts/peer_scores.py`](contracts/peer_scores.py) uses GenVM v0.2.16 Python SDK, the kit's runner header, and passes `genvm-lint` ([`data/genvm_lint.txt`](data/genvm_lint.txt)).

1. `post_matrix(matrix_csv, matrix_sha256)`: the call reverts unless the SHA-256 matches. The matrix ([`data/matrix.csv`](data/matrix.csv), 18,959 bytes, 1,812 rows `item,seat,report,kind`, integers only) is stored with its hash.
2. `compute()` re-hashes the stored matrix and computes CA for all 23 seats in exact integer arithmetic. The Δ test is `N·n(x,y) > n(x)·n(y)`, scores are kept as reduced fractions with `math.gcd`, and each score is published as ⌊score·10⁶⌋. No float is ever created, because calldata cannot encode floats (the receipts atlas's first deployment failed on exactly that). Every validator re-executes the same code, so agreement means identical bytes.

| Step | Transaction | Result |
|---|---|---|
| deploy | `0x075173bb625692f37504a730fb285d994424757c0ab6378271473da0180e4ae7` | MAJORITY_AGREE |
| post_matrix (1,812 rows, SHA-256 `4b46693f…5251`) | `0x8505d8bb8456b3f71c1426094870ea487a8a9118f6a2dd8d30d84672ee272f44` | MAJORITY_AGREE |
| compute | `0xefbc8d368e7f57857f66d1379e6152336d91464d7d9ea9c5f9c5eb30461b0237` | MAJORITY_AGREE; 23 of 23 scores identical to offline |
| compute (repeat) | `0xf738ce51692b9cc281f5ac2ce3518226027ea4dd0bde15f0ffaef1f00ab02e43` | MAJORITY_AGREE; identical again |

Raw receipts: [`data/live/`](data/live/) (pinned in its `SHA256SUMS`). Run record: [`data/live_run.json`](data/live_run.json). The always-agree seat (seat 20) returned `20:0:795:339`: score 0 ppm, over 795 peer pairs on 339 items.

## 4. Results, controls and sensitivities

Per-validator scores are in [`data/scores.csv`](data/scores.csv) (CA in ppm and float, DMI, majority agreement, gold accuracy, votes, reject votes, eligibility). Bootstrap and permutation draws are in [`data/bootstrap.json`](data/bootstrap.json).

| Sensitivity | Rounds | Eligible validators | Spearman(CA, gold) |
|---|---:|---:|---:|
| Main | 339 | 15 | 0.50 |
| Drop abstain or invalid proposals (pre-registered) | 294 | 13 | **−0.26** |
| Round 0 only (pre-registered) | 313 | 13 | 0.18 |
| Without prediction-market-resolution (not in the pre-registration; written into the analysis code before its first run) | 256 | 10 | **−0.25** |

What the table shows:

1. **C1 rests on the prediction-market abstentions.** When a leader proposed UNKNOWN, validators who rejected were "right" by the pre-registered rule and also agreed with each other. Remove those rounds and the correlation is negative. A peer score rewards validators for agreeing on *when* to object, which matched the gold rule there and not elsewhere.
2. **The always-agree seat is exactly at zero; the problem is the real validators' noise.** Every eligible validator scored above zero on the full data (lowest 7,749 ppm). With 4 to 8 rejections each, a resample that drops a few co-rejections pushes some of them to or below zero. So the always-agree seat is below every eligible validator on the full data but in only 9.1% of resamples; it ranks between 1st and 8th from the bottom (of 18) in 95% of them. C2 also fails on the full data itself: the constant-YES seat (10,339 ppm) scores above the lowest eligible validator (7,749 ppm).
3. **Majority agreement does not reward always-agree here.** Its 93% sits mid-pack, because most real validators also agreed 89% to 98% of the time. C2b's premise needs a network where honest validators dissent more often than these did.
4. **Gold accuracy prefers the copier.** At 80.2%, always-agree beats 10 of 15 real validators, because 272 of 339 proposals were right and reject votes were right only 46% of the time.

## 5. Limitations and strongest counter-argument

**Strongest counter-argument: this is a power failure, not evidence against peer prediction.** Peer-prediction guarantees are asymptotic in the number of tasks, and here each validator has 23 to 58 votes and 2 to 8 rejections. On the full data the score did what theory says: the copier scored exactly 0 and every eligible real validator scored above it. I agree this is the most likely reading. The study does not show that peer prediction fails on GenLayer. It shows that on the ~800 gold-labelled votes the kit has today, it cannot yet rank validators or isolate lazy ones reliably. The C1 interval (−0.31 to 0.67) is consistent both with a strong relationship and with none.

Other limitations:

* **Studionet, not Bradbury or mainnet.** The 20 validators are GenLayer's hosted test configuration (12 model families), not independent operators with stake at risk.
* **Votes, not answers.** A vote says "same as the leader" or "not"; scoring answers would need validators' own labels, which receipts do not publish.
* **Items are not independent.** The same question appears in several rounds (rotations, repeats, six languages), so bootstrap intervals that resample rounds are somewhat too narrow.
* **The gold rule matters.** Counting abstentions as wrong proposals is a choice (pre-registered); it drives C1. Under the other choice, C1 is negative.
* **Selection.** Idle seats (cancelled at quorum) are missing, and the atlas found that cancellation is not random by gateway and model family. The slowest validators' dissent is under-recorded.
* **Synthetic seats are offline only.** No lazy validator was run on the network; the probes vote on every item, while real validators vote on about 40.
* **C3 shows deterministic recomputation, not correct inputs.** The contract proves that consensus computes the same scores from the posted matrix. That the matrix reflects the receipts is shown offline by `verify.py` (cell by cell, from raw receipts).
* **Excluded data.** token-verification-benchmark's receipts lack seat addresses; multilingual borderline cases lack gold.

## 6. Reproduce

```
python reproduce.py        # offline, about a minute: input SHA-256 check, genvm-lint, build, analysis, verify, leak scan, MANIFEST, pytest
```

Live run (already done; resumable, never re-sends a finished step, hard cap 10 transactions):

```
/tmp/glv/bin/python -m pps.live submit
```

Etiquette: every HTTP request is spaced ≥ 2.6 s apart (< 25 per minute) and carries the User-Agent `glkit-peer-prediction/1.0 (research; clarke-validator-kit)`. The throw-away key lives in `~/.config/glkit/keys.json` under role `peerpred`. It is written only under an exclusive lock on `keys.json.lock` and is never printed or saved here. The leak scan ([`data/leak_scan.json`](data/leak_scan.json)) checks every file in this folder against every key in `keys.json`: 0 hits.

Requirements: [`requirements.txt`](requirements.txt). Tests: `python -m pytest` (39; contract tests run the real GenVM Python SDK in direct mode).

## References

* Shnayder, Agarwal, Frongillo, Parkes. "Informed Truthfulness in Multi-Task Peer Prediction." EC 2016.
* Kong. "Dominantly Truthful Multi-task Peer Prediction with a Constant Number of Tasks." SODA 2020.
* Qiu, Carroll, Allen. "Truthfulness Despite Weak Supervision: Evaluating and Training LLMs Using Peer Prediction." arXiv 2601.20299.
* George. "Uncommon answers: deposit sizes, lazy strategies, and peer prediction." Kleros blog, 2024 (cited in [canary-transactions](../canary-transactions/)).
* Kit studies used as data: jury-vs-single, judge-bias-replication, multilingual-consensus, prediction-market-resolution, receipts-atlas.
