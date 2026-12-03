# A fair reliability score for GenLayer validators

**Raw timeout rates blame validators for transactions that were slow for everyone. This report builds a score that removes that effect, applies it to every five-validator round on chain 4221, and checks whether poor reliability follows operators from one deployment to the next.**

Data: [`data/bradbury.json`](data/bradbury.json) (full Bradbury table). Votes come from the [full-history scan](../full-history/); the clustering that motivates the score is in the [vote-independence study](../vote-independence/).

---

## TL;DR

1. **The score:** a validator's timeouts minus the number expected from how the other four validators behaved in the same rounds. A validator that only times out when others do scores about zero.
2. **On Bradbury, 61% of timeouts are solo** (nobody else in the round timed out), so most are the node's own fault.
3. **Five validators stand out after the correction,** and they account for 174 of the 258 timeouts in the table (67%): StakingCabin, blockscope and Finoa Consensus Services at 17–19 points above expectation, RubyNodes at 7 and one unnamed validator at 5.
4. **16 of 46 validators have never timed out** in a five-validator round.
5. **The three worst are repeat cases.** StakingCabin, blockscope and Finoa were also 9–11 points above expectation on the retired deployment. Across all 38 operators present on both, though, scores don't carry over (rank correlation 0.04): most operators who had problems fixed them.
6. **The correction matters most on a troubled network.** On the retired deployment one validator with a 3.2% raw timeout rate turns out to be 7 points *better* than expected, because it sat in rounds where others failed far more.

---

## 1. The score

For each validator, over the five-validator rounds it sat in:

- **observed** = its timeout votes;
- **expected** = for each round, the share of the *other four* validators that timed out, summed over rounds;
- **excess** = (observed − expected) ÷ seats, in percentage points.

Expected is what the validator would show if it were exactly as reliable as its round-mates on the same transactions. A z-value (excess over a Poisson spread) marks which scores are beyond chance.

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

- RubyNodes shows why the correction helps: 9.4% raw, but 8.8 of its 31 timeouts were expected from its rounds, so its excess is 6.8 points.
- GenLayer Labs 10 has 10 timeouts, yet only 2 were solo and 6.8 were expected: it is not an outlier.
- Negative scores (down to −2.3) belong to validators that answered in rounds where others timed out.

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

Matching the 38 operators present on both deployments:

- **Three persist:** StakingCabin (+10.3 → +19.2), blockscope (+9.0 → +18.5), Finoa (+11.3 → +16.9). Each got worse.
- **One recovered completely:** Brightlystake went from the worst score (+35.5) to zero timeouts on Bradbury.
- **Overall there is no carry-over:** the rank correlation of scores between deployments is 0.04.

So poor reliability is usually a fixable setup problem, and three operators haven't fixed theirs across two networks.

## 4. Recommendations

1. **Publish this score** (or a similar context-adjusted one) per validator and epoch. It needs only public vote events.
2. **Use it, not the raw rate, in any reputation or penalty rule,** so validators aren't punished for slow transactions.
3. **Contact the three persistent operators.** Together they caused 132 of Bradbury's 258 tabled timeouts.
4. **Show delegators the solo-timeout count,** which is the simplest honest signal of node health.

## 5. Limits

- Five-validator rounds only; validators with fewer than 150 Bradbury seats are excluded.
- Operators are matched by moniker, which they choose themselves.
- A timeout can come from the node, its LLM provider or its network; the chain can't separate them.
- "Expected" assumes round-mates are a fair comparison. A validator that often sits with unreliable peers gets a more forgiving baseline.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
