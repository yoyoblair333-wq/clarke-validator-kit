# Do GenLayer validators vote independently? Evidence from 156,000 votes

**GenLayer's security argument is a jury argument: several validators, ideally running different models, judge each result, and a majority of independent judges is more reliable than one. This study tests the "independent" part on every vote ever revealed on chain 4221 (24,725 on Bradbury, 108,135 on the retired third deployment, five-validator rounds only).**

Data: [`data/stats.json`](data/stats.json), [`data/contested.json`](data/contested.json). Test: [`analyze.py`](analyze.py). Votes come from the [full-history scan](../full-history/).

---

## TL;DR

1. **Dissent is a property of the transaction, not the validator.** If one validator in a round votes disagree, each other validator in that round disagrees 38% of the time, against a base rate of 1–2%. Pairs of validators disagree together 25 to 50 times more often than independence predicts. That is what a working jury looks like: they see the same bad output.
2. **But when the jury splits, it splits like a coin.** In contested rounds, two validators chosen at random agree with each other only 50% of the time. **178 decisions were settled by a single vote** (3–2 or 2–3).
3. **Validators are not interchangeable.** On contested rounds, some validators disagree 82% of the time and others 17% (χ² = 137.6, df 40, p ≈ 10⁻¹²). So the outcome of a borderline transaction depends on which five validators are drawn.
4. **A few pairs vote alike or opposite far beyond chance.** Three of 23 testable pairs: two that agree 78–85% of the time and one that agrees only 16% of the time.
5. **Timeouts cluster too.** Rounds with two or more timeouts are 7 times more common on Bradbury than independent failures would give (46 observed, 6.5 expected). Many timeouts are caused by the transaction, so per-validator timeout rates overstate node faults.

---

## 1. Method

A round is the set of reveals for one transaction up to the last vote. Votes: agree (finished with return or with error), disagree, timeout. For each failure type I compare:

- the observed number of rounds with 0–5 such votes against the number expected if validators failed independently at their own individual rates;
- observed pair co-occurrences against the product of the two validators' rates;
- the failure rate of a validator given that another validator in the same round failed.

A **contested round** has at least one agree and at least one disagree.

## 2. Dissent comes in groups

| | Bradbury | d3 |
|---|---:|---:|
| Five-validator rounds | 4,945 | 21,627 |
| Disagree votes, share of seats | 0.97% | 2.1% |
| Rounds with ≥2 disagree votes: observed / expected if independent | **62 / 4.7** | **562 / 93** |
| Pair co-disagreements: observed / expected | 239 / 4.8 | 2,391 / 97 |
| P(disagree, given another validator in the round disagrees) | **37.5%** | **38.4%** |
| Unanimous 5–0 disagree | 12 | 113 |

The two networks have different operators, parameters and traffic, yet the conditional rate is almost identical (37.5% and 38.4%). Validators mostly disagree for a common reason: the leader's output.

## 3. Contested rounds are near coin-flips

| Split (agree–disagree) | Bradbury | d3 |
|---|---:|---:|
| 4–1 | 41 | 227 |
| 3–2 | 20 | 88 |
| 2–3 | 14 | 56 |
| 1–4 | 4 | 55 |
| Contested with at least one timeout | 17 | 429 |
| **Contested, total** | **96 (1.9%)** | **855 (4.0%)** |
| **Decided by one vote** | **34** | **144** |

Across all pairs of validators that sat together in contested rounds, they cast the same vote **50% of the time** on both networks. Once a round is contested at all, knowing one validator's vote tells you almost nothing about another's. A 3–2 result is therefore weak evidence, and with a different draw of five it could easily have gone the other way.

## 4. Validators differ in strictness

Share of a validator's votes that were *disagree*, on contested rounds only:

| d3 (≥40 votes each) | Votes | Disagree |
|---|---:|---:|
| TuDudes | 61 | 82% |
| HoodRun | 108 | 55% |
| 01node | 124 | 53% |
| *all validators together* | 3,535 | *40%* |
| GenlayerLabs 2 | 42 | 24% |
| Encapsulate | 70 | 23% |
| Stakely | 94 | 17% |

Homogeneity is rejected on d3 (χ² = 137.6, df 40, p = 1.2 × 10⁻¹²) and, with far fewer contested rounds, on Bradbury (χ² = 36.3, df 22, p = 0.028; range 9% to 82%).

This cuts both ways:

- **Good:** validators really are different judges. Different models, prompts or settings are the likeliest cause, and that diversity is what the jury argument needs.
- **Risky:** a borderline transaction's fate depends on the draw. Five lenient validators and five strict ones would return opposite verdicts on the same input.

## 5. Pairs that move together

Among the 23 d3 pairs with at least 20 shared contested rounds (expected agreement 50%):

| Pair | Shared rounds | Agreement | z |
|---|---:|---:|---:|
| Chainbase – GenLayer Foundation | 67 | 78% | +4.5 |
| Stakely – GenLayer Foundation | 26 | 85% | +3.5 |
| 5ElementsNodes – HoodRun | 58 | 16% | −5.2 |

All three survive a Bonferroni correction for 23 tests. The likeliest explanation is a shared (or opposite) model or configuration; I can't see validators' models from the chain, so this is a pointer for operators, not an accusation. A pair that always votes alike counts as one juror, not two.

## 6. Timeouts cluster as well

| | Bradbury | d3 |
|---|---:|---:|
| Timeout votes, share of seats | 1.1% | 3.2% |
| Rounds with ≥2 timeouts: observed / expected | 46 / 6.5 | 609 / 181 |
| P(timeout, given another validator in the round timed out) | 11.6% | 14.5% |

So a large share of timeouts comes from transactions that are slow for everyone. The persistent offenders named in the [full-history study](../full-history/) (about 20% timeout rates against 1.2% for the network) are still real outliers, but a fair reliability score should count a timeout less when others in the same round also timed out.

## 7. What this means

1. **The simple jury model doesn't apply.** Votes are strongly correlated through the shared input, and where they aren't (contested rounds) they are close to random. The safety of a verdict depends on the margin, not on the fact of a majority.
2. **Treat one-vote margins as unresolved.** 178 decisions rested on a single vote. Options: automatically add validators on 3–2 (as appeals do), or mark such results so applications can wait for more confirmation.
3. **Publish each validator's strictness and pair correlations.** They are computable from public votes, as shown here, and they tell delegators and builders more about a validator than uptime does.
4. **Select committees for diversity, not only by stake.** If validators declared a model family, the draw could avoid seating correlated pairs together.
5. **Weight timeouts by context** in any slashing or reputation rule.

## 8. Limits

- Bradbury has only 96 contested rounds, so its per-validator and pair results are indicative. The d3 results carry the statistics.
- "Strictness" mixes model differences with configuration, prompt handling and node health; the chain can't separate them.
- Correct disagreement and incorrect disagreement look the same in votes. A strict validator may be the one that is right.
- Studio's early-stop behaviour (cancelled votes) does not apply here: on these deployments every committee member's vote is revealed.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
