# Prior art and the delta

## "Who Judges Matters: Measuring Family-Conditioned Preference in LLM-as-Judge Panels" (arXiv 2609.17857, v1, 15 Sep 2026)

Read from the arXiv abstract page and the HTML full text (https://arxiv.org/abs/2609.17857).

**What it does.** Four open-weight families (Llama 3.1, Qwen 2.5, Gemma 2, Yi 1.5) judge each other's answers in a fully crossed **pairwise** design, both orders, 9,312 judgements. It shows that a common per-family statistic is confounded with candidate quality, and proposes an estimator that holds the candidate family fixed and compares judges. Reported same-family lift: 3.4 to 8.4 percentage points; global statistic 0.067 (95% CI 0.053 to 0.084), permutation p = 0.0002. Adding judge-side likelihood of the text reduces the controlled coefficient by 61%, which the authors call "descriptive attenuation rather than causal mediation". In its limitations it states that a stronger mechanism experiment would vary predictability or familiarity while keeping response quality fixed.

**What it does not do.** Every judge always reads both candidate texts; there is no condition in which the judge is blind to the text it rewards. It does not separate familiarity (a judge preferring text its family would write) from shared correctness or shared errors. It has no consensus protocol, no validators and no live network.

**Delta of this study.**

| | Who Judges Matters | This study |
|---|---|---|
| Setting | Offline LLM-as-judge panel, pairwise preference | Live GenLayer studionet consensus, binary agree/disagree votes on a leader's output |
| Families | 4 open-weight | 12 configured validator families (hosted) |
| What varies whether the judge reads the text | Nothing (always reads it) | The equivalence mode: in strict / code comparison no model reads the leader's output; in `prompt_comparative` / `prompt_non_comparative` it does |
| Mechanism test | Likelihood attenuation (descriptive) | Interaction of same-family affinity with mode (pre-registered ratio test), plus a controlled-leader placebo and gold-label shares |
| Result | Same-family lift exists and tracks likelihood | Same-family affinity exists **without** any model reading the leader's text (blind OR 0.26), and is not stronger where a model reads it (ratio 0.24, 95% CI 0.08 to 0.72) |

**Overlap verdict: partial, concept only.** Both measure a family-conditioned effect in model judgements. The paper does not test anchoring; this study's contribution is that test, on a live network, and its answer (no anchoring increment detected; the affinity is present in blind comparison).

## Kit work this builds on

- `research/receipts-atlas`: source of the seat table and of the effect under study (OR 0.39). Reproduced here as 0.388 [0.275, 0.549] before splitting by mode.
- `research/decorrelated-consensus`: found studionet's error correlation is one shared item-difficulty factor and that family-repulsive selection did not reduce wrong verdicts. Its gold seat table is re-used for the gold-label shares (X2).
- `research/equivalence-benchmark` and `research/greybox-league`: by design, the same inputs ran under every equivalence mode; used for the by-design cross-check (X1).
- `research/comparator-greyboxing`: its leader returns a supplied text, so the leader's family cannot shape the output; used as the placebo (K2).
- `research/consensus-noise-floor`: the same model on the same short prompt returns identical bytes 480 of 481 times, which is the mechanism by which same-family seats agree under exact comparison.
