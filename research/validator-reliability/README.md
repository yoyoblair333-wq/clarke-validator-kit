# A fair reliability score for GenLayer validators

**Raw timeout rates blame validators for transactions that were slow for everyone. This report builds a score that removes that effect, applies it to every five-validator round on chain 4221, and checks whether poor reliability follows operators from one deployment to the next.**

Data: [`data/bradbury.json`](data/bradbury.json) (full Bradbury table and summary figures). The per-round votes, the full table for the retired deployment and the matched-operator list are not in this folder, so those parts can't be recomputed from it. Votes come from the [full-history scan](../full-history/); the clustering that motivates the score is in the [vote-independence study](../vote-independence/).

---

## TL;DR

1. **The score:** a validator's timeouts minus the number expected from how the other four validators behaved in the same rounds. A validator that times out no more often than its round-mates on the same transactions scores about zero.
2. **On Bradbury, about 61% of timeouts are solo** (168 of 273; nobody else in the round timed out), so most are specific to one validator's setup (node, LLM provider or network) and not to the transaction.
3. **Five of the 46 validators with at least 150 seats stand out.** They cast 174 of the 258 timeouts in the table (67%; 64% of all 273): StakingCabin, blockscope and Finoa Consensus Services at 17–19 points above expectation, RubyNodes at 7 and one unnamed validator at 5. Nodes.Guru (16 timeouts in 54 votes) has a higher raw rate but too few seats to score.
4. **16 of the 46 scored validators have never timed out** in a five-validator round.
5. **The three highest names repeat.** StakingCabin, blockscope and Finoa were also 9–11 points above expectation on the retired deployment. Across all 38 names matched on both, the picture is mixed: rank correlation 0.04, linear correlation 0.36.
6. **The correction matters most on a troubled network.** On the retired deployment one validator with a 3.2% raw timeout rate sits 7 points below what its round-mates showed in the same rounds, probably because it was active in a worse period.

---

## 1. The score

For each validator, over the five-validator rounds it sat in:

- **observed** = its timeout votes;
- **expected** = for each round, the share of the *other four* validators that timed out, summed over rounds;
- **excess** = (observed − expected) ÷ seats, in percentage points.

Expected is what the validator would show if it were exactly as reliable as its round-mates on the same transactions. z = (observed − expected) ÷ √max(expected, seats × network rate). The five flagged validators stay significant after a Bonferroni correction for 46 tests. The test treats rounds as independent; one outage spanning many rounds would inflate z, most plausibly for the unnamed validator (11 timeouts).

## 2. Bradbury

Network timeout rate 1.1%. Validators with at least 150 seats:

| Validator | Seats | Timeouts | Raw rate | Solo | Expected | Excess (pts) | z |
|---|---:|---:|---:|---:|---:|---:|---:|
| StakingCabin | 247 | 50 | 20.2% | 42 | 2.5 | **+19.2** | 28.8 |
| blockscope | 204 | 40 | 19.6% | 33 | 2.3 | **+18.5** | 25.2 |
| Finoa Consensus Services | 234 | 42 | 17.9% | 34 | 2.5 | **+16.9** | 24.6 |
| RubyNodes | 329 | 31 | 9.4% | 24 | 8.8 | **+6.8** | 7.5 |
| (no moniker) | 181 | 11 | 6.1% | 10 | 2.3 | **+4.8** | 5.8 |
| GenLayer Labs 10 | 519 | 10 | 1.9% | 2 | 6.8 | +0.6 | 1.3 |
| globalneturion | 385 | 6 | 1.6% | 2 | 3.5 | +0.6 | 1.2 |
| *39 others* | | | 0–1.1% | | | −0.1 to −2.3 | |

- RubyNodes shows why the correction helps: its round-mates timed out often enough that a validator of average reliability in the same rounds would have had 8.8 timeouts. It had 31, an excess of 6.8 points.
- GenLayer Labs 10 has 10 timeouts, only 2 of them solo, against 6.8 expected from its round-mates: it is not an outlier.
- Negative scores (down to −2.3) belong to validators that answered in rounds where others timed out. Scores sum to zero, so a few outliers push their round-mates negative; a negative score is not evidence of an above-average node.

## 3. Does unreliability follow the operator?

The retired deployment gives a second, larger sample (network timeout rate 3.2%):

| Validator | Seats | Raw rate | Excess (pts) |
|---|---:|---:|---:|
| Brightlystake | 2,624 | 37.4% | +35.5 |
| ValidatorVN | 2,230 | 12.7% | +11.4 |
| FCS (Finoa) | 2,172 | 12.8% | +11.3 |
| StakingCabin | 2,085 | 12.4% | +10.3 |
| Blockscope | 1,759 | 10.5% | +9.0 |
| TuDudes | 1,516 | 8.2% | +6.1 |
| HoodRun | 2,176 | 3.2% | **−7.3** |
| 5ElementsNodes | 3,646 | 0% | −7.9 |

Matching names across the two deployments gives 38 pairs, matched by moniker (ignoring letter case) and counting FCS as Finoa Consensus Services, which is my assumption. My earlier reports counted 37 without that pair. No wallets are shared between deployments, so identity rests on self-chosen names.

- **Three names show high excess on both:** StakingCabin (+10.3 → +19.2), blockscope (+9.0 → +18.5), Finoa/FCS (+11.3 → +16.9).
- **One recovered completely:** Brightlystake went from the highest score (+35.5) to zero timeouts on Bradbury. ValidatorVN and TuDudes are not in the Bradbury table, so of the four outliers that can be matched, three persist.
- **Overall the correlations disagree:** rank correlation 0.04, linear correlation 0.36. The first is dominated by the roughly 30 operators near zero on both networks, the second by the three repeat cases.

The chain does not show the cause. A single LLM provider with no fallback, sync lag or an unattended testnet node would all look like this. These are testnet results from a network that is days old (204–247 seats each), and they say nothing about these operators' performance elsewhere.

## 4. Recommendations

1. **Publish this score** (or a similar context-adjusted one) per validator and epoch. It needs only public vote events.
2. **Use it, not the raw rate, in any reputation or penalty rule,** so validators aren't punished for slow transactions. The docs say Timeout votes are penalized, but the slashing page doesn't say how.
3. **Give the three repeat names a heads-up.** Validators under those names cast 132 of Bradbury's 258 tabled timeouts, and the cause is probably something they can find quickly.
4. **Show delegators the solo-timeout count,** which is the simplest signal specific to one validator.

## 5. Limits

- Five-validator rounds only; validators with fewer than 150 Bradbury seats are excluded (116 seats and 15 timeouts in total). Votes outside five-validator rounds are also excluded, so rates here are slightly below the [full-history](../full-history/) figures.
- Validators active in different periods or on different contracts are not strictly comparable. The retired deployment also carried scripted test traffic.
- Operators are matched by moniker, which they choose themselves.
- A timeout can come from the node, its LLM provider or its network; the chain can't separate them.
- "Expected" assumes round-mates are a fair comparison. A validator that often sits with unreliable peers gets a more forgiving baseline.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
