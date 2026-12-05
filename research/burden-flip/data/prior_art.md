# Prior art and what this study adds

Searched 5 December 2026 (UTC): arXiv, NeurIPS 2026 and ICML 2025 proceedings, and every study in this kit.

## Outside the kit

| Work | What it already shows | What this study adds |
|---|---|---|
| Hwang, Lee, Kang, Lee, Jung, *When Wording Steers the Evaluation: Framing Bias in LLM Judges* (arXiv [2601.13537](https://arxiv.org/abs/2601.13537)) | Asking a judge "is P?" and "is not-P?" gives contradictory answers for all 14 judges (5.7% for the most robust, over 50% for some small models). Identical-prompt re-runs disagree only about 0.8%. Directional tendencies differ by model family. | A different edit: the question stays the same and only the **default rule** (who carries the burden) changes. The disagreement is used as a **per-item wrongness detector** and scored against gold labels on items the network already got wrong while unanimous. |
| Huang, *Decomposing Yes–No Bias in LLM Moral Judgment: Stance, Position, Word, and Verdict* (NeurIPS 2026; arXiv [2607.05552](https://arxiv.org/abs/2607.05552)) | Crossed 2×2(×2) designs separate stance from position, word and verdict effects. Most apparent yes–no bias is a surface effect. Some models keep a verdict attachment that counterbalancing hides. | No decomposition is attempted here. The study tests a single, contract-level lever (the default) on legal-reading items and on a live multi-validator consensus, not on single-model moral dilemmas. |
| Liu, Kondo, Atarashi, Takeuchi, Li, Saito, Kashima, *Counterfactual Evaluation for Blind Attack Detection in LLM-based Evaluation Systems* (arXiv [2507.23453](https://arxiv.org/abs/2507.23453)) | A counterfactual re-score: the same answer is judged against a deliberately wrong reference, and an attack is flagged if the judge approves both times. | The same logic (re-ask under a counterfactual condition, flag if the verdict does not move or moves) is turned into a **finality gate**: finalize only if the verdict survives the flipped default. Here the target is honest shared error, not an attack, and the gate runs on chain. |
| Kim, Garg, Peng, Garg, *Correlated Errors in Large Language Models* (ICML 2025; [PMLR v267](https://proceedings.mlr.press/v267/kim25e.html)) | Different LLMs agree on most of their errors, so ensembles and LLM juries inherit shared mistakes. | Measures one concrete cause of the shared error on a live consensus network (a shared prompt default) and tests whether a single changed default exposes it. |

## Inside the kit

| Kit work | What it found | Relation |
|---|---|---|
| [jury-vs-single](../../jury-vs-single/) | 11 of 12 jury errors were "no" on gold-"yes" items and followed the prompt default; it named varying the default as an untested hypothesis. | **Overlap, stated first:** that study proposed the idea. This study tests it, pre-registered, on its items and its exact prompt. |
| [difficulty-aware-finality](../../difficulty-aware-finality/) (DAF) | Agreement signals (votes and re-runs) miss 14 of 68 wrong accepted verdicts; on legal rounds the calibrated fast path had 20.2% error at 71.2% coverage. | Uses DAF's rounds and its 14 "safe-looking" errors as the targets, and DAF's M1 score as the baseline for the AUROC control. |
| [tools/glmorph](../../../tools/glmorph/) | Meaning-preserving edits moved 0 of 45 verdicts on calm seeds. | Shows that harmless wording changes do not move confident verdicts. The flip is a deliberate **meaning-changing** edit to the decision rule, so the two results do not conflict. |
| [decorrelated-consensus](../../decorrelated-consensus/), [vote-independence](../../vote-independence/) | Errors share an item-difficulty factor that committee choice does not dilute. | This study tests a probe that is not an agreement signal. |

## Overlap verdict

Wording and framing sensitivity of LLM judges is established (Hwang et al.; Huang). So is counterfactual re-scoring as a detector (Liu et al.) and the fact that LLM errors are correlated (Kim et al.). The idea of changing this kit's prompt default comes from jury-vs-single. What is new here: changing the **decision rule's default** as a **per-item wrongness detector**, scored against gold labels on items that a live consensus got wrong while unanimous, and **gated on chain** inside a consensus protocol (FlipGate), with the result compared against agreement-based detection on the same items.
