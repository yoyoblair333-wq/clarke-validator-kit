# What an appeal does to finality time: 33 appealed Bradbury transactions timed

**GenLayer's docs say the appeal window pauses while a validator appeal is voting and can be reduced after an unsuccessful one. This study times every appealed transaction on Bradbury to see what happens in practice.**

Data: [`data/stats.json`](data/stats.json). It builds on my [consensus-timing study](../consensus-timing/), which found a 1,800-second window for transactions that were not appealed.

---

## TL;DR

1. **The timing fits a window that pauses during appeal voting, as documented.** In 30 validator appeals that did not change the outcome's finality path (29 ended `Accepted` again, one in a leader timeout), accepted-to-finalized minus the time spent voting is 1,803 to 1,818 seconds (median 1,811). Ordinary transactions take 1,811 to 1,817.
2. **A failed appeal did not measurably shorten the window on Bradbury.** The docs describe a reduction as a governance-set parameter, and GenLayer Studio's default is 20%. A 20% cut, whether of the whole window or of the time remaining, would need three to six minutes of unexplained delay before finalization in every one of the eight most informative cases. Ordinary transactions are finalized within about 15 seconds.
3. **A failed appeal did not restart the window.** Four appeals were filed 43 to 972 seconds after acceptance, and each finalized earlier than a restarted window would allow, by 26 to 956 seconds.
4. **In these cases a failed appeal delayed finality by about the length of its vote.** The median vote took 15 seconds; the longest took 186.
5. **One appeal round never produced a decision,** and that transaction finalized 2,404 seconds after acceptance, about ten minutes later than normal.
6. **Most of these appeals were filed almost at once:** 25 of the 30 within 8 seconds of acceptance, which suggests automated testing. That limits the evidence: only eight cases separate the possible rules.

---

## 1. What the docs say

From the appeal-process page: "The appeal-window duration and its reduction after an unsuccessful validator appeal are governance-managed parameters. The window pauses while a validator appeal is voting. A successful appeal gives the recomputed transaction a fresh window."

The finality page says the duration is set by protocol configuration and that applications should not assume a fixed number of seconds. Neither page gives current values. GenLayer Studio's example configuration sets a 30-second window with a 20% reduction per failed appeal.

## 2. Method

- Bradbury has 33 transactions with an `AppealStarted` event in my consensus scan.
- For each I took block timestamps for the first decision (`Accepted`, or `LeaderTimeout` for leader appeals), the appeal, the next decision after the appeal, and `Finalized`.
- **Voting time** is from the appeal's block to the next decision's block. **Net** is first-decision-to-finalized minus voting time.
- If the window pauses and is not reduced, net should equal the ordinary window (about 1,811 to 1,817 seconds including the delay before someone finalizes). If it were reduced by 20%, net would be near 1,450. If the window restarted, the time from the appeal's decision to finalization would be about 1,800 however late the appeal was filed.

## 3. Failed validator appeals (30)

| | Seconds |
|---|---:|
| Net, minimum | 1,803 |
| Net, median | 1,811 |
| Net, maximum | 1,818 |
| Ordinary transactions (4,678), 10th to 90th percentile | 1,811 – 1,817 |

The cases that separate the hypotheses:

| Transaction | Appeal filed after acceptance | Voting | Accepted → finalized | Net |
|---|---:|---:|---:|---:|
| `0xa3f74fa3…` | 6 | 186 | 1,993 | 1,807 |
| `0x71a615dd…` | 6 | 97 | 1,905 | 1,808 |
| `0x1d33ef17…` | 7 | 96 | 1,904 | 1,808 |
| `0xa59c0a11…` | 5 | 43 | 1,859 | 1,816 |
| `0x2c8edd85…` | 43 | 13 | 1,830 | 1,817 |
| `0x2a9d8a27…` | 111 | 8 | 1,825 | 1,817 |
| `0x9135d17b…` | 156 | 8 | 1,819 | 1,811 |
| `0x57d6360b…` | 972 | 9 | 1,825 | 1,816 |

Each rule predicts the earliest moment a transaction could be finalized. Subtracting that from the observed time gives the delay the rule implies. A negative delay means the transaction finalized before the rule allows, which rules it out. With W = 1,800, a = seconds before the appeal and v = voting time:

| Transaction (a / v) | Pause, no cut: W + v | No pause: W | Cut 20% of window: 0.8W + v | Cut 20% of remaining time | Restart after appeal: a + v + W |
|---|---:|---:|---:|---:|---:|
| 6 / 186 | 7 | 193 | 367 | 366 | 1 |
| 6 / 97 | 8 | 105 | 368 | 367 | 2 |
| 7 / 96 | 8 | 104 | 368 | 367 | 1 |
| 5 / 43 | 16 | 59 | 376 | 375 | 11 |
| 43 / 13 | 17 | 30 | 377 | 368 | −26 |
| 111 / 8 | 17 | 25 | 377 | 355 | −94 |
| 156 / 8 | 11 | 19 | 371 | 340 | −145 |
| 972 / 9 | 16 | 25 | 376 | 182 | −956 |

- **Pause with no cut** is the only rule that gives the ordinary delay (7 to 17 seconds) in all eight rows.
- **Restart** is ruled out by the four late appeals. The four long-vote rows can't tell a restart from a pause, because those appeals were filed within seconds of acceptance.
- **No pause** would need the delay before finalization to grow with the length of the vote (up to 193 seconds), which nothing else suggests.
- **Either kind of 20% cut** would need three to six minutes of delay every time. They are not strictly impossible, since I observe when finalization happened and not when it became possible, but ordinary transactions are finalized in about 15 seconds.
- A window restarted with exactly the time that was left would look identical to a pause. Timing can't separate those.
- Net is a few seconds under the ordinary figure in most cases (median 1,811 against 1,814), which is within what one-second timestamps on two block boundaries can produce.

In 29 of the 30 the decision after the appeal was `Accepted` again, so the appeal failed. In one (`0xf766983f…`) it was a leader timeout; its timing fits the same pattern, and I haven't looked into why the appeal round ended that way. One appeal was filed 11 seconds after acceptance, 25 within 8 seconds and four later than 40.

## 4. Leader appeals (2)

Two transactions first ended in a leader timeout and were appealed late in their window (1,240 and 1,407 seconds in). Both finalized about 1,920 seconds after the first decision, with 22 and 30 seconds of voting, so net was about 1,895. That is roughly 85 seconds longer than a failed validator appeal. Two cases are too few to say whether leader appeals extend the window or whether something else happened.

## 5. The appeal that never resolved

Transaction `0x0d720050…` was accepted, appealed 75 seconds later, and has no decision event after the appeal. Three validators in its appeal round committed and did not reveal (they are the three unrevealed votes noted in my [stake-economics](../stake-economics/) and [idleness-bans](../idleness-bans/) studies). It finalized 2,404 seconds after acceptance, about 590 seconds later than an ordinary transaction. That would fit an appeal round running to a timeout while the window was paused, but one case can't establish that or the timeout's length.

## 6. Why this matters

- **For builders:** in the cases observed, a failed appeal against a transaction cost about the length of its vote, typically 15 seconds, and did not buy a second half hour of delay. A stalled appeal round cost ten minutes once.
- **For the team:** the docs mention a reduction after an unsuccessful appeal. On Bradbury today it is zero or too small to measure. If that is intended, a line in the docs would stop integrators from planning around Studio's 20%.

## 7. Recommendations

1. **Publish the current reduction parameter per network** alongside the window length.
2. **Document what happens to the window when an appeal round stalls,** including the round's timeout.
3. **Note in the Studio docs that its 30-second window and 20% reduction are local defaults,** not testnet values.

## 8. Limits

- 33 appealed transactions on one testnet deployment; none of the appeals succeeded, so the "fresh window after a successful appeal" rule is untested.
- 25 of the 30 validator appeals were filed within 8 seconds of acceptance, so only eight cases separate the candidate rules, and only four rule out a restart.
- All of this assumes the ordinary window is 1,800 seconds, which is itself inferred from timing.
- The data file gives shortened transaction ids and seconds, not full hashes and block numbers.
- Timestamps have one-second resolution and I measure when finalization happened, not when it became possible.
- The window length and the absence of a reduction are inferred from timing, not read from contract parameters.
- My fee-split audit counts 35 transactions with an appeal-bond event; this scan has 33 with an appeal event. I haven't reconciled the two.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
