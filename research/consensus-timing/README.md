# How long does consensus take on Bradbury? 4,829 transactions timed phase by phase

**This study times every step of GenLayer's consensus on Bradbury, from submission to finality, using block timestamps for 4,678 ordinary transactions. It finds how fast acceptance is, how long the appeal window really is, and which part of a round sets the pace.**

Data: [`data/stats.json`](data/stats.json). Events come from the scan used in the [full-history study](../full-history/), head block 807,454.

---

## TL;DR

1. **Acceptance is fast:** a median of 17 seconds from submission to an accepted result, 36 seconds at the 90th percentile and 108 at the 99th.
2. **The appeal window is 30 minutes, and finalization follows it within seconds.** Accepted-to-finalized is between 1,800 and 1,820 seconds in 98.4% of transactions (median 1,814). The docs describe the window but I couldn't find its length in them.
3. **So finality takes about 30.5 minutes, and consensus speed barely matters to it.** The 17 seconds of consensus is under 1% of the wait.
4. **Acceptance got slower when outside operators joined:** a median of 7 to 8 seconds in epochs 2 and 3, when only the 11 GenLayer Labs validators were voting, and 18 to 19 seconds in every epoch since.
5. **The slowest validator in a round sets its pace, and it is rarely a Labs validator.** Labs validators are the last to commit in 5% of their rounds; other validators are last in 30% of theirs, and a few in more than half.
6. **Blocks are not a clock on this chain.** The same 30-minute window spans anywhere from 112 to 2,824 blocks, so any rule or dashboard that counts blocks will mislead.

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

The step from about 8 to about 18 seconds happens at epoch 4, when validators outside GenLayer Labs first earned seats ([stake-economics study](../stake-economics/)). It has been flat since, so adding more validators after that did not slow things further.

## 3. Acceptance to finality

| Accepted → finalized (seconds) | Transactions |
|---|---:|
| 1,800 – 1,810 | 86 |
| 1,811 – 1,820 | 4,515 |
| 1,821 – 1,830 | 55 |
| 1,831 – 1,900 | 13 |
| Over 1,900 | 9 |

- The minimum is 1,801 seconds and the median 1,814. The window is 1,800 seconds, and someone finalizes within about 15 seconds of it closing almost every time.
- The slowest finalization came 2,390 seconds after acceptance, about 10 minutes late.
- Submission to finality: median 1,832 seconds (30 minutes 32 seconds), 99th percentile 1,925.
- The 159 transactions that were not ordinary (33 with an appeal, 30 with a leader rotation, 11 with a validator replaced) still finalized in a median of 1,844 seconds and a maximum of 2,421, for the 147 I could time.

## 4. Which validator sets the pace

A round is accepted only after all five validators commit and reveal, so the last one to commit holds everyone up. For each validator with at least 150 ordinary rounds (46 validators) I counted how often it was the only one in the last commit block. With five validators, an even share is 20%.

| Group | Validators | Last to commit | First to commit |
|---|---:|---:|---:|
| GenLayer Labs | 11 | 5.1% | 32.5% |
| All others | 35 | 29.6% | 4.0% |

Most often last:

| Validator | Rounds | Last to commit |
|---|---:|---:|
| SenseiNode | 247 | 74.1% |
| BlackNodes | 354 | 61.3% |
| 01node | 335 | 51.9% |
| Blocmates X Firstset | 317 | 49.2% |
| P-OPS Team | 337 | 49.0% |

- The one outside validator that keeps pace with Labs is AuroraX Labs (last in 0.6% of rounds, first in 36.9%), so outside operators can match it.
- Being last is not a fault. These validators answered correctly and in time. It reflects how long their node and LLM provider take, and possibly where they are hosted.
- The leader is last to commit in only 7.7% of rounds.

## 5. Blocks are not a clock

| Phase (ordinary transactions) | Median blocks | 90th pct | 99th pct | Max |
|---|---:|---:|---:|---:|
| Submission → leader activated | 1 | 3 | 8 | 39 |
| Activated → proposal | 1 | 7 | 20 | 227 |
| Proposal → all committed | 5 | 12 | 30 | 300 |
| All committed → last reveal | 5 | 9 | 18 | 53 |
| Submission → accepted | 13 | 28 | 62 | 460 |
| Accepted → finalized | 185 | 431 | 1,706 | 2,824 |

The accepted-to-finalized row is the same fixed 1,800 seconds in every case, yet it ranges from 112 blocks (10th percentile) to 2,824. The chain produces blocks when there is activity, not on a timer. My earlier reports quote some latencies in blocks; they should be read as ordering, not time.

## 6. Why this matters

- **For builders:** an app that waits for finality waits half an hour whatever the contract does. An app that can act on acceptance waits about 17 seconds. The docs already offer both modes for messages; these are the numbers behind that choice.
- **For the team:** shaving consensus time has almost no effect on finality. The appeal window is the lever.
- **For operators:** time to commit is measurable from public events, and a validator that is last in half its rounds is the one setting the network's acceptance time.

## 7. Recommendations

1. **Document the appeal window length** (1,800 seconds on Bradbury) next to the finality explanation.
2. **Publish time-to-commit per validator** on the portal, as information, not as a penalty.
3. **Quote latencies in seconds, not blocks,** in docs and dashboards.

## 8. Limits

- One testnet deployment, eight epochs, light load of about 600 transactions per epoch.
- 151 ordinary transactions (3%) lack a timestamp because of RPC rate limits; they are spread across the scan and I have no reason to think they differ.
- "Last to commit" is measured in blocks, so two validators in the same block tie and neither is counted. It depends on who else is in the round: a validator that mostly sits with Labs validators will be last more often.
- I did not measure why some validators are slower (model, provider, hardware, region).
- Block timestamps have one-second resolution and are set by the sequencer.
- The appeal window is inferred from the timing, not read from the contract.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
