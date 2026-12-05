# Prior art and overlap

Searched: the READMEs of every study under `research/`, the kit's contracts and integrations (for "confidence",
"surprisingly popular", "Prelec", "peer prediction"), arXiv and NeurIPS/ICML listings for surprisingly-popular
aggregation of LLM answers and verbalized-confidence calibration. Search date: 5 December 2026 (UTC).

## Outside the kit

| Work | What it does | Relation to this study |
|---|---|---|
| Prelec, Seung, McCoy, "A solution to the single-question crowd wisdom problem", *Nature* 541 (2017) | Surprisingly-popular (SP) rule: pick the answer whose actual share exceeds its predicted share | The SP rule used here, unchanged, for a binary label with predicted yes-shares in steps of 10% |
| Denisov-Blanch, Kazdan, Chudnovsky, Schaeffer, Guan, Adeshina, Koyejo, "Consensus is Not Verification: Why Crowd Wisdom Strategies Fail for LLM Truthfulness", arXiv 2603.06612 | Five aggregation rules (majority, highest confidence, confidence-weighted, prediction-weighted, SP) over many samples on five benchmarks; no rule beats single samples consistently; SP helps on some benchmarks and hurts on others; verbalized confidence tracks agreement about as well as accuracy | The result replicated. Differences here: the samples are the independent seats of real consensus rounds, not one model's resamples; the items are chosen as the ones where accepted verdicts were wrong; the label is the only thing consensus compares |
| Vishwarupe, Shadbolt, Alwazae, "A Second Judge is Not a Second Opinion: Correlated Error and Silent Failure in LLM Verifiers", NeurIPS 2026 workshop | Open-weight judges reported mean confidence 0.94–0.95 at 0.41–0.46 accuracy; correlated judges add little independent evidence | The overconfidence half replicated (confidence on wrong verdicts) |
| Ai, Pan, Simchi-Levi, Tambe, Xu, "Beyond Majority Voting: LLM Aggregation by Leveraging Higher-Order Information", arXiv 2510.01499 (ICML 2026) | Optimal Weight and Inverse Surprising Popularity aggregation | Related SP-style rules; not implemented here |
| Li et al., "ConfTuner: Training Large Language Models to Express Their Confidence Verbally", arXiv 2508.18847 (NeurIPS 2025) | Fine-tuning with a tokenized Brier loss to make verbal confidence calibrated | Context: the models in the studionet pool are used as served, untuned; the on-chain Brier table is the kind of score ConfTuner trains on |

## Inside the kit

| Kit study | What it does | What this study adds |
|---|---|---|
| [peer-prediction-scoring](../../peer-prediction-scoring/) | Scores validators by Correlated Agreement and DMI from votes alone, on chain in exact integers | Uses neither CA nor DMI. Asks each seat for two extra self-reports (stated confidence, predicted yes-share) that consensus ignores, and scores them against gold |
| [difficulty-aware-finality](../../difficulty-aware-finality/) | Detects risky verdicts before finality from vote split, re-run agreement, abstain and appeal flags | Uses no re-runs. Tests the two self-report signals it did not have, on the same kind of items its X1 analysis found invisible to agreement |
| [burden-flip](../../burden-flip/) (sibling) | Freezes the item set (blindspot_v1) and studies a change to the default instruction | The item set is used read-only, hash-checked; this study keeps the original default-"no" instruction |

**Overlap verdict.** The statistics are existing work: AUROC of verbalized confidence, the SP rule, Brier score and
calibration tables. The negative result on SP and confidence replicates Denisov-Blanch et al. and Vishwarupe et al.
No kit study asks validators for stated confidence or predicted peer shares, and none computes SP. New here: the
first replication inside a running consensus protocol, with the self-reports carried in each seat's receipt but kept
out of the equivalence check; scoring on gold on items pre-selected as agreement-blind; an exact integer Brier /
calibration / SP scorer on chain, checked against the offline numbers; and the observation, fixed before the data,
that SP over a round's seats can never overturn a unanimous round.
