# How long does consensus take on Bradbury? 4,678 transactions timed from submission to finality

**This study times GenLayer's consensus on Bradbury from submission to acceptance to finality, using block timestamps for 4,678 ordinary transactions, and orders the steps in between by block. It measures how long acceptance takes, how long the appeal window is in practice, and which validators a round waits for.**

Data: [`data/stats.json`](data/stats.json). Events come from the scan used in the [full-history study](../full-history/), head block 807,454.

---

## TL;DR

1. **Acceptance takes a median of 17 seconds** from submission for ordinary transactions (96.8% of all), 36 seconds at the 90th percentile and 108 at the 99th.
2. **The timing fits a 1,800-second (30-minute) appeal window, with finalization usually within 20 seconds of it closing.** Accepted-to-finalized is between 1,800 and 1,820 seconds in 4,601 of 4,678 transactions (98.4%), never less than 1,801, and more than 100 seconds late in 9. This is for transactions that were not appealed. The docs call the duration a governance-managed parameter, tell apps not to assume a fixed number of seconds, and give no current value.
3. **So for an ordinary transaction at this load, finality takes about 30.5 minutes** and the 17 seconds of consensus is under 1% of the wait.
4. **Committees with outside validators take about twice as long as all-Labs committees.** In epochs 2 and 3 only GenLayer Labs validators voted and the median was 7 to 8 seconds; since epoch 4 it has been 18 to 19. Within epochs 4 to 10, the few all-Labs committees still took 8 seconds, and one outside validator in the committee was enough to make it 15.
5. **The last validator to commit is almost always an outside one.** In mixed committees with a single last committer, it was an outside validator in 3,070 of 3,094 rounds (99.2%). When a committee had four Labs validators and one outside validator, the outside one was last in 168 of 172.
6. **Block counts are not a measure of time on this chain.** The same 30-minute wait spans from 112 blocks (10th percentile) to 2,824, so any estimate that converts blocks to time will mislead.

---

## 1. Method

- Bradbury has 4,988 transactions in the scan. I call a transaction **ordinary** if it had one leader, one proposal, no rotation, no replacement and no appeal, was accepted once and finalized: 4,829 (96.8%).
- For each one I took the blocks of its `NewTransaction`, `Accepted` and `Finalized` events and fetched their timestamps. The public RPC rate-limited me; 4,678 of the 4,829 have all three timestamps.
- Sub-phases (activation, proposal, commits, reveals) are measured in blocks only, and I use them for order, not duration.

## 2. Submission to acceptance

| | Median | 90th pct | 99th pct | Max |
|---|---:|---:|---:|---:|
| Submission → accepted (seconds) | 17 | 36 | 108 | 224 |

By epoch (median / 90th / 99th percentile, seconds):

| Epoch | Transactions | Median | 90th | 99th |
|---:|---:|---:|---:|---:|
| 2 | 612 | 7 | 30 | 69 |
| 3 | 596 | 8 | 23 | 39 |
| 4 | 565 | 18 | 39 | 108 |
| 5 | 552 | 18 | 33 | 106 |
| 6 | 519 | 19 | 39 | 112 |
| 7 | 590 | 19 | 42 | 108 |
| 8 | 557 | 18 | 40 | 129 |
| 9 | 563 | 19 | 42 | 109 |
| 10 (partial) | 124 | 19 | 42 | 138 |

Epochs 2 and 3 had only GenLayer Labs validators committing (11 and 7 of them). From epoch 4 there were 37 to 48 validators, with Labs casting 31% to 42% of commits. The median has been flat since epoch 4.

Time alone could explain a step like that (a software release, heavier contracts), so I also compared committees inside epochs 4 to 10, by how many of the five validators were outside Labs:

| Outside validators in the committee | Rounds | Median seconds to accept | 90th pct |
|---:|---:|---:|---:|
| 0 | 15 | 8 | 14 |
| 1 | 170 | 15 | 24 |
| 2 | 700 | 16 | 33 |
| 3 | 1,251 | 19 | 38 |
| 4 | 1,051 | 20 | 44 |
| 5 | 316 | 21 | 45 |

All-Labs committees in the later epochs are as fast as they were in epochs 2 and 3, so the step is about who is in the committee, not about when. Only 15 rounds were all-Labs, so that row is thin. Rounds led by a Labs validator took a median of 14 seconds, others 20.

## 3. Acceptance to finality

| Accepted → finalized (seconds) | Transactions |
|---|---:|
| 1,800 – 1,810 | 86 |
| 1,811 – 1,820 | 4,515 |
| 1,821 – 1,830 | 55 |
| 1,831 – 1,900 | 13 |
| Over 1,900 | 9 |

- The minimum is 1,801 seconds and the median 1,814. That fits a window that is currently 1,800 seconds on Bradbury for un-appealed transactions, with someone calling the finalization within 20 seconds of it closing in 98.4% of cases. I measure when finalization happened, not when it became possible.
- The slowest finalization came 2,390 seconds after acceptance, about 10 minutes late.
- Submission to finality: median 1,832 seconds (30 minutes 32 seconds), 99th percentile 1,925.
- The 159 transactions that were not ordinary are: 33 with an appeal, 30 with a leader rotation, 11 with a validator replaced and 3 with an activator replaced (these overlap), 73 that ended in a leader timeout with no rotation, 5 accepted but not yet finalized at the scan, and 4 others. The 147 of them I could time finalized in a median of 1,844 seconds and a maximum of 2,421.

## 4. Which validator a round waits for

In every ordinary round all five validators committed before the reveal phase began, so the commit phase lasts as long as its slowest member. In 4,007 of the 4,829 rounds (83%) one validator alone was in the last commit block; the rest are ties and are left out. For each validator with at least 150 ordinary rounds (46 validators) I counted how often it was that last one. If the five were interchangeable the share would be about 17% (20% less the ties).

| Group | Validators | Last to commit | First to commit |
|---|---:|---:|---:|
| GenLayer Labs | 11 | 5.1% | 32.5% |
| All others | 35 | 29.6% | 4.0% |

These two rows are not independent: if Labs validators commit early, someone else in the committee has to be last. The Labs figure also includes epochs 2 and 3, where every committee was all-Labs and a Labs validator had to be last. The four Labs validators that sat mostly in mixed committees are last in 0.6% to 1.0% of their rounds.

Mixed committees make the cleanest test, because every validator there sits beside both kinds. Among rounds with a single last committer:

| Outside validators in the committee | Rounds | Last committer was an outside validator | Share if interchangeable |
|---:|---:|---:|---:|
| 1 | 172 | 168 (97.7%) | 20% |
| 2 | 709 | 702 (99.0%) | 40% |
| 3 | 1,235 | 1,224 (99.1%) | 60% |
| 4 | 978 | 976 (99.8%) | 80% |

Most often last (the ranking is a continuum, and it is commit order in blocks, not measured seconds):

| Validator | Rounds | Last to commit |
|---|---:|---:|
| SenseiNode | 247 | 74.1% |
| BlackNodes | 354 | 61.3% |
| 01node | 335 | 51.9% |
| Blocmates X Firstset | 317 | 49.2% |
| P-OPS Team | 337 | 49.0% |
| globalneturion | 371 | 47.4% |
| Nansen | 364 | 45.6% |
| ITRocket | 330 | 43.3% |
| RubyNodes | 322 | 41.3% |
| OriginStake | 339 | 39.5% |

- Among outside validators, AuroraX Labs has the same profile as the Labs validators (last in 0.6% of rounds, first in 36.9%), and GenLayer Foundation is rarely last (4.4%).
- Being last is not a fault: these validators committed and revealed within the protocol's time limits. I did not measure why they take longer. Node version and settings, model, LLM provider, hardware and hosting region are all candidates, and so is anything the Labs validators share that others don't.
- The leader is last to commit in only 7.7% of rounds.
- The commit phase is about 5 of the 13 median blocks to acceptance. I did not measure who reveals last.

## 5. Blocks are not a clock

| Phase (ordinary transactions) | Median blocks | 90th pct | 99th pct | Max |
|---|---:|---:|---:|---:|
| Submission → leader activated | 1 | 3 | 8 | 39 |
| Activated → proposal | 1 | 7 | 20 | 227 |
| Proposal → all committed | 5 | 12 | 30 | 300 |
| All committed → last reveal | 5 | 9 | 18 | 53 |
| Submission → accepted | 13 | 28 | 62 | 460 |
| Accepted → finalized | 185 | 431 | 1,706 | 2,824 |

The accepted-to-finalized row is about 1,810 seconds in nearly every case, yet it ranges from 112 blocks (10th percentile) to 2,824. Block production on this chain is uneven. The docs describe it as an Arbitrum Orbit chain, Bradbury shares it with two other deployments, and the node setup guide notes that another network on the same chain can raise the block rate. My earlier reports quote some latencies in blocks; they should be read as ordering, not time.

**Correction to my first Bradbury report.** What [that report](../bradbury-consensus/) called finality (creation to last vote, median 19 seconds) is acceptance. Finality is about 30.5 minutes. Its 90th percentile of 73 seconds covered all 238 transactions in a nine-hour window; the 36 seconds here covers ordinary transactions over the whole history. I have not reconciled those two figures.

## 6. Why this matters

- **For builders:** at Bradbury's current settings an app that waits for finality waits at least about 30 minutes, longer if the transaction is appealed, and the window is a changeable parameter. An app that can act on acceptance waits about 17 seconds. The docs already offer both modes for messages; these are the numbers behind that choice.
- **For the team:** at this load, time to finality is almost entirely the appeal window, which is a security setting and not something this study can advise on. Time to acceptance is set by the slowest committee member.
- **For operators:** commit order is visible in public events, and a validator that is last in half its rounds is the one its committees wait for.

## 7. Recommendations

1. **Publish the current appeal-window value per network** (about 1,800 seconds on Bradbury today) and expose the deadline in `gen_getTransactionLifecycle`, so apps can read it as the docs advise instead of guessing.
2. **Publish commit timing per validator** on the portal, as information, not as a penalty. Seconds would be better than the block order I could measure.
3. **Quote latencies in seconds, not blocks,** in docs and dashboards.

## 8. Limits

- One testnet deployment, eight full epochs and part of a ninth, light load of about 520 to 640 transactions per epoch. None of this says how timing behaves under congestion.
- 151 ordinary transactions (3%) lack a timestamp because of RPC rate limits. Coverage is 94% to 99% in every epoch.
- "Last to commit" is measured in blocks, so two validators in the same block tie and neither is counted (17% of rounds). Block order is when a commit was included, which may differ slightly from when it was sent.
- The Labs-versus-outside comparison is observational. The mixed-committee table controls for time and committee make-up, not for workload or infrastructure.
- Ordinary transactions exclude every rotation, replacement and appeal by definition, so the 99th percentile and maximum understate the real tail.
- Finalization needs someone to send the call, so the 11 to 17 second lag reflects whoever is doing that today.
- The data file holds aggregates only. The per-transaction data and scripts are not published with this report.
- I did not measure why some validators are slower.
- Block timestamps have one-second resolution and are set by the sequencer.
- The appeal window is inferred from the timing, not read from the contract.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
