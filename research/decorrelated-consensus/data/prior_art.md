# Prior art and the delta claimed here

Searched 4 to 5 December 2026 (web search and reading the papers below), plus every README under `research/` in this kit. "Delta" is what this study adds that I could not find anywhere. If a reader knows of earlier work that already does it, I will correct this file the same day.

## 1. Jury theorems with correlated voters

| Work | What it establishes | Relation to this study |
|---|---|---|
| Ladha (1992), *AJPS* "The Condorcet jury theorem, free speech, and correlated votes" | Majority competence survives positive correlation if average pairwise correlation is small enough | Supplies the direction; gives no committee-selection or sizing rule |
| Kaniovski (2010) and Kaniovski & Zaigraev (2011), *Theory and Decision* ([robust CJT paper](https://Serguei.Kaniovski.wifo.ac.at/fileadmin/pdf/condorcet_robust.pdf)) | Bahadur-type representations of correlated votes; optimal jury size can be finite under correlation | Same family of models as section 3 of THEORY.md; no mechanism |
| Dietrich & Spiekermann (2013); Pivato (2017) "Epistemic democracy with correlated voters"; [SEP "Jury Theorems"](https://plato.stanford.edu/Entries/jury-theorems/) | With a common cause (shared evidence / difficulty), majority reliability converges to a limit below 1 | The "floor" used here. This study measures it for GenLayer validators and derives the appeal consequence |

## 2. Effective number of LLM judges and correlated LLM errors

| Work | What it does | What it does not do |
|---|---|---|
| Kim et al., "Correlated Errors in Large Language Models", ICML 2025 ([PMLR](https://proceedings.mlr.press/v267/kim25e.html), [arXiv 2506.07962](https://arxiv.org/abs/2506.07962v1)) | Models agree on ~60% of their errors across leaderboards; larger and more accurate models are more correlated | No selection, no stake, no sizing |
| Kohli, "Nine Judges, Two Effective Votes", [arXiv 2605.29800](https://arxiv.org/pdf/2605.29800) | Kish n_eff = k/(1+(k-1)phi_bar) for LLM judge panels: 9 judges are worth 2.0 to 2.5 votes; same-family pairs only slightly more correlated than cross-family; one judge per family does not restore independence | Diagnostic only: proposes no selection procedure, no sizing rule, gold labels needed |
| Hossain, Yousefi & Lim, "Agreement Overstates Evidence", [arXiv 2609.22512](https://arxiv.org/pdf/2609.22512) | Ledoit-Wolf shrunk error-correlation matrix from 25-100 trusted labels; n_eff; ceiling 1/rho_bar; a pre-registered test that family/prompt diversity lowers correlation was **not** supported; "CorrFilter" discounts agreement by the correlation submatrix | No stake-preserving selection, no appeal sizing, no posterior given the vote split, no blockchain |
| Shu, "Blind to the Pivotal Vote", [arXiv 2608.06940](https://arxiv.org/pdf/2608.06940) | Aggregate n_eff hides where help happens; gates a verifier to one-vote-margin queries | No selection, no weighting by stake, no consensus |
| Kota, multi-agent AI oracles for prediction markets, [arXiv 2605.30802](https://arxiv.org/pdf/2605.30802.pdf) | Pairwise error correlations 0.53 to 0.69 between three models; escalation when not unanimous | Hand-picked agents; no selection or sizing rule |

## 3. Quorums of AI validators

| Work | What it does | What it does not do |
|---|---|---|
| He & Yu, "Semantic Quorum Assurance", [arXiv 2606.08021](https://arxiv.org/pdf/2606.08021) | Defines pairwise failure correlation rho_ij from adjudicated logs; a **greedy deterministic** selector adds validators under a correlation threshold and family/archetype bounds; reliability (not stake) weights | Not stake-proportional, not randomized (predictable), no marginal-preservation guarantee, quorum sizes set by consequence bucket, not derived from a correlation target; gold-free estimation not addressed |
| He & Yu, "The Honest Quorum Problem: Epistemic BFT", [arXiv 2607.16109](https://arxiv.org/pdf/2607.16109) | Quorum conditions q > f + e_delta with an upper-tail "coherent invalid endorsement" budget; a common-mode floor theorem | Committee selection is a Pareto minimisation over budgets, no stake rule, no effective-N, no on-chain estimator |

**These two are the closest prior art.** They already measure correlation among AI validators and let it shape the quorum. The delta claimed here is narrower and is stated in section 7.

## 4. Sortition and survey sampling

| Work | What it does | Relation |
|---|---|---|
| Flanigan, Goelz, Gupta, Hennig & Procaccia, "Fair algorithms for selecting citizens' assemblies", *Nature* 596 (2021) ([PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8387237/)) | Distribution over panels that satisfies representation quotas while maximising the minimum individual selection probability | Same structure: a distribution over committees with controlled marginals. Quotas there are on declared features; here there are no quotas and the "feature" is measured error correlation |
| Deville & Tillé (1998) pivotal method; Grafström, Lundström & Schelin (2012) local pivotal method ([BalancedSampling docs](https://cran.r-project.org/web/packages/BalancedSampling/refman/BalancedSampling.html); [Statistics Canada](https://www150.statcan.gc.ca/n1/pub/12-001-x/2018002/article/54953/03-eng.htm)) | Fixed-size sampling with **exact** inclusion probabilities that spreads the sample in an auxiliary space | **The selection algorithm used here is this method, unchanged.** The new part is the space (validator error correlation estimated on chain without gold), the hash-only randomness, and the use as a consensus committee rule |

## 5. Blockchain committee selection and dispute resolution

| System / work | Committee rule | Correlation-aware? |
|---|---|---|
| Ethereum beacon chain | RANDAO + swap-or-not shuffle, uniform over active validators | No |
| Kleros ([yellow paper](https://kleros.io/yellowpaper.pdf)) | Jurors drawn with probability proportional to staked PNK; each appeal roughly doubles jurors (2n+1) | No; appeal size fixed by rule, not by measured correlation |
| UMA DVM ([Kleros/UMA comparison](https://blog.kleros.io/kleros-and-uma-a-comparison-of-schelling-point-based-blockchain-oracles)) | Token-weighted vote of all holders | No |
| Chainlink OCR | Fixed oracle committee, f < n/3 Byzantine | No (fault model is independent Byzantine nodes) |
| Bittensor Yuma consensus | Stake-weighted median of validator weights, clipping outliers | Penalises deviation from consensus, which is the opposite of rewarding independence |
| Cypherium, US 11,411,721 / 11,516,006 ([Justia](https://patents.justia.com/patent/11411721)) | Committee reconfiguration by PoW/PoS/age; signing rounds | No diversity or correlation |
| "Deterministic bounds in committee selection" [arXiv 2409.10727](https://www.arxiv.org/pdf/2409.10727); QSort quadratic sortition (ethresear.ch) | Stake fairness / concentration | No error correlation |
| GenLayer Optimistic Democracy (docs) and kit study `pq-committee-vrf` | Stake-weighted (√stake) random committees, N+2 appeal ladder; hash-only verifiable draw | No error correlation |

## 6. Gold-free accuracy and agreement estimation

Platanios, Blum & Mitchell, "Estimating accuracy from unlabeled data" ([UAI 2014](https://www.auai.org/uai2014/proceedings/individuals/313.pdf)) and the probabilistic-logic follow-up ([NeurIPS 2017](https://proceedings.neurips.cc/paper/2017/hash/95f8d9901ca8878e291552f001f67692-Abstract.html)) use the identity "disagreement rate = e_a + e_b − 2·P(both wrong)" for binary outputs. Peer-prediction scoring (Shnayder et al. 2016; kit study `peer-prediction-scoring`) uses co-variation without gold. **The identity used here is theirs.** What is new is combining it with sparse blind canaries for the marginals, as an on-chain integer ledger.

## 7. Kit overlap

| Kit study | Overlap |
|---|---|
| `replicate-od-security` | Measured rho = 0.52 and showed appeals buy ×1.19 instead of ×35. **This study takes that as the problem**; its receipts are one of the inputs |
| `ai-monoculture` | Effective number (1/HHI) of gateways and model families by **count**; recommends a diversity indicator. Not error correlation, no selection rule |
| `receipts-atlas` | Same-family leader affinity OR 0.39 (votes, no gold) |
| `peer-prediction-scoring` | Its gold-labelled vote table is the main input here; it scores validators, it does not select committees |
| `independent-execution` | Blind canaries; used here as the source of the marginal error rates the ledger needs |
| `pq-committee-vrf` | Hash-only √stake draw. Complementary: its beacon could feed the seed here |

## 8. The delta, precisely

Not new: measuring LLM error correlation; Kish n_eff; the correlated jury theorem and its floor; the pivotal method; the disagreement identity; diversity-constrained AI quorums (He & Yu).

Claimed new, as one combined mechanism (I found no single source with all of it, and no source with items b or d):

a. an **on-chain integer correlation ledger** for validators that is gold-free except for blind canaries (pairwise disagreement counts from ordinary receipts + canary marginals), with shrinkage;
b. **correlation-repulsive sortition that preserves each validator's stake-derived inclusion probability exactly** (local pivotal method in the error-correlation metric, SHA-256 randomness, no discrete-log assumption), so that faking or mis-measuring correlation cannot change anyone's seat share, only who they sit with;
c. **correlation-aware appeal sizing and a split-conditioned posterior** in exact rational arithmetic inside GenVM: the minimum number of appeals that meets P(wrong final) ≤ ε, or a flag that ε is unreachable at the measured correlation;
d. an evaluation on real gold-labelled consensus receipts, which shows where the selection part helps (clone/sybil capture) and where it does not (today's honest-error correlation on studionet).
