# When is a GenLayer verdict safe to settle on? A confirmation policy for contracts and bridges, from the survival of 4,933 accepted Bradbury verdicts

**A lending protocol, an insurance payout or a bridge that acts on a GenLayer result must pick a moment to act. It can act on `Accepted`, about 17 seconds after submission, or on `Finalized`, about 30.5 minutes after. GenLayer's docs say only "wait for Finalized if you need irreversible settlement", and no study in this kit says what the 30 minutes in between buy. This one measures it. On Bradbury, 30 of the 31 appeals ever filed against an accepted verdict came in the first 3 minutes of the 30-minute window. An accepted verdict that was still unchallenged after 3 minutes was appealed later only 1 time in 4,903, and no appeal came after 16.2 minutes. "No result" verdicts behave the opposite way: both of their appeals came late, at 69% and 78% of the window. The output is a four-tier settlement policy with a stated risk for each tier, plus a machine-readable copy that an EVM relay can load.**

Date: December 4, 2026. Network: Bradbury (chain 4221), consensus events to block 807,454. Policy for machines: [`policy/settlement-policy.v1.json`](policy/settlement-policy.v1.json) (schema: [`policy/settlement-policy.schema.json`](policy/settlement-policy.schema.json); reference evaluator: [`settlement/policy.py`](settlement/policy.py) `decide()`). Code: [`settlement/`](settlement/). Tests: [`tests/`](tests/) (33). No new chain reads: the chain RPC was not reachable from this machine, so every number comes from files that earlier studies saved, copied with provenance into [`data/inputs.json`](data/inputs.json). A read-only [collector page](collector/index.html) collects the per-transaction data that would make the curves exact and extend them to the retired deployment, where 353 appeals overturned a result (section 8).

![When appeals arrive after acceptance](charts/appeal_survival.png)

## Key numbers

| | |
|---|---|
| Accepted verdicts followed from acceptance to finalization | **4,933** |
| Of these, ever appealed | 31 (0.63%; Kaplan–Meier 95% band 0.44% to 0.89%) |
| Appeals filed within 8 s / 60 s / 3 min of acceptance | 25 / 27 / **30** of 31 (median 6 s) |
| Latest appeal on an accepted verdict | **972 s** (54% of the window); none in the last 828 s of any window |
| Accepted verdicts whose result did not survive | **0** in the vote record; **1** on a conservative reading (an appeal 6 s after acceptance, followed by a LeaderTimeout decision at 20 s) |
| P(an accepted verdict changes), all time | 0.02% (1 of 4,933; 95% upper 0.096%) |
| **Residual risk after waiting 3 min with no appeal seen** | appealed later: 1 of 4,903 (95% upper **0.097%**); changed: planning bound **0.014%** (1 in 7,176) |
| Residual risk when acting at acceptance | appealed later: 95% upper 0.85%; changed: planning bound 0.12% (1 in 819) |
| "No result" verdicts (LeaderTimeout / Undetermined) | about 82; 2 appealed, at **1,240 s and 1,407 s**; 1 became Accepted at 1,437 s. About **60×** the change rate of accepted verdicts (1.2% against 0.02%) |
| After `Finalized` | no change possible: the docs, and the formal model's `A01_FinalIsStable` / `A02_NoAppealAfterFinality` over 30.9 million states |
| Time from submission until a consumer may act (median / p99) | provisional 17 s / 108 s · fast lane 3.3 min / 4.8 min · finalized 30.5 min / 32.1 min (worst seen 40.1 min) |
| Fastest change observed (studionet, 30 s window) | an overturning appeal decided **20.2 s** after acceptance; the new result was accepted at 44.7 s |

"Planning bound" multiplies the 95% upper bound on "appealed later" by the 95% upper bound on Bradbury's overturn rate per appeal (1 of 31, upper 14.4%). It is deliberately pessimistic and is not a joint confidence interval. "If every late appeal won" drops the second factor.

## How this differs from existing kit work

The input data overlap with earlier studies. The questions and the outputs do not. The closest items, and what each one already does:

| Kit item | What it already answers | What this study adds |
|---|---|---|
| [appeal-window](../appeal-window/) | How an appeal moves the *finalization time*: the window pauses during voting, is not cut by 20% on Bradbury, and does not restart. It published the appeal filing times used here. | Turns those filing times into a *hazard of challenge against time since acceptance*, and asks a different question: how likely is a result to change *after you have already acted*, as a function of how long you waited? |
| [appeal-economics](../appeal-economics/) | Who pays and who is paid in an appeal; the 2.5× rule. | Uses only its count of returned bonds, as supporting evidence for the one possible change. |
| [full-history](../full-history/) / [consensus-timing](../consensus-timing/) | Event counts, overturn rates (60% on the retired deployment, 0 on Bradbury), and the accepted-to-finalized distribution. | Uses that distribution to prove that nobody leaves the risk set before 1,801 s. That fact makes the survival curves exact without per-transaction data. |
| Dashboard Appeals Explorer (`dash/src/appeals`) | A live list of every appeal in a chosen window: rates, outcomes, bonds, time to final. | Has no time-since-acceptance hazard, no conditional risk and no recommendation. The collector here reuses its topics and its outcome rule (appeal round result vs the result before it). |
| [formal-model](../formal-model/) | Proves that a finalized result never changes, within its model. | Quantifies the risk *before* finality, and turns both into a policy. |
| [jury-fairness](../jury-fairness/) | The stake a coordinated group needs to capture an appeal jury. | Uses its 7-seat figure for the adversarial case that waiting cannot fix (section 7). |

New here, and in no other kit item: the challenge-hazard and residual-risk curves, a confirmation table in the style used for chain reorgs, the finding that "no result" verdicts carry late risk, a four-tier policy as a JSON file with a tested reference evaluator, and a collector that brings the retired deployment's 353 overturns into the same analysis.

## What can change an accepted verdict

Checked against the GenLayer docs at commit `264e880` (`finality.mdx`, `appeal-process.mdx`, `messages.mdx`, `reading-data.mdx`, `rollup-integration.mdx`, `transaction-statuses.mdx`) and, where the docs are silent, against Bradbury and Studio behaviour that this kit has measured.

1. **An appeal on the transaction itself.** Anyone can appeal during the window by paying the quoted charge. A validator appeal re-votes the existing proposal with N + 2 fresh validators. If their majority differs, the transaction is recomputed. *Visible on chain* as `AppealStarted` before anything changes.
2. **A successful appeal on an earlier, still non-finalized transaction to the same contract.** The docs: it "can return later non-finalized transactions in that contract's queues for recomputation". Your transaction can change without anyone appealing it. *Also visible in advance*: watch `AppealStarted` on that contract's earlier non-final transactions.
3. **Nothing after `Finalized`.** The docs say that an appeal must come before finalization. The formal-model study checked `A01_FinalIsStable` and `A02_NoAppealAfterFinality` over 30,897,488 states.
4. **Things that cannot be undone even before finality.** On-acceptance messages "are not revoked by a later appeal" and can be emitted again after an appeal. External messages (to EVM) are emitted only on finalization.

How long the window lasts on Bradbury:
- It is about **1,800 s** (consensus-timing: accepted-to-finalized never under 1,801 s in 4,678 transactions).
- It pauses while a validator appeal votes, and a failed appeal cuts it by a few seconds at most (appeal-window).
- After a **leader** appeal it carries over instead of restarting (formal-model, classes B6 and B7).

The docs call the length a governance parameter and tell applications to read the lifecycle instead of assuming a number. On studionet (30 s window) the saved records confirm the documented "fresh window after a successful appeal": in all three successful appeals the deadline was exactly 30 s after the new decision (section 6).

## Results

### 1. Challenge risk is front-loaded

Of the 31 appeals on accepted verdicts:
- 25 came within 8 seconds, with a median of 6 s. That is the reaction time of automated appellants.
- 30 came within 3 minutes.
- The last came at 972 s.

The Kaplan–Meier curve of "not yet appealed" ends at 99.37% (95% band 99.11% to 99.56%). The curve is exact on [0, 1,800 s] without per-transaction finalization times, because no accepted transaction finalized before 1,801 s: the only way to leave the risk set early is the event itself (checked in `tests/test_inputs_and_risk.py`).

### 2. The confirmation table

The question this answers: *if I wait w seconds after acceptance, see no appeal and then act, how likely is the result to change afterwards?* The table has the same shape as the confirmation-depth guidance written for chain reorganisations, with time since acceptance in place of block depth.

![Residual risk by wait](charts/residual_risk.png)

| Wait after acceptance (no appeal seen) | Appeals filed later | P(appeal later), 95% upper | P(change), planning bound | P(change) if every late appeal won |
|---|---:|---:|---:|---:|
| 0 (act on Accepted) | 31 of 4,933 | 0.847% | 0.122% (1 in 819) | 0.847% |
| 10 s | 6 of 4,908 | 0.241% | 0.035% (1 in 2,878) | 0.241% |
| 30 s | 5 of 4,907 | 0.214% | 0.031% (1 in 3,241) | 0.214% |
| 1 min | 4 of 4,906 | 0.186% | 0.027% (1 in 3,722) | 0.186% |
| 2 min | 2 of 4,904 | 0.128% | 0.018% (1 in 5,408) | 0.128% |
| **3 min** | **1 of 4,903** | **0.097%** | **0.014% (1 in 7,176)** | **0.097%** |
| 5, 10 or 15 min | 1 of 4,903 | 0.097% | 0.014% (1 in 7,176) | 0.097% |
| 20 min to window close | 0 of 4,902 | 0.061% | 0.0088% (1 in 11,360) | 0.061% |
| **Finalized** | none possible | 0 | 0 | 0 |

Read the bottom rows with care. From 3 minutes on, the bound barely moves. From 20 minutes on, what remains is the **sample-size floor**: no event among 4,902 verdicts allows up to 0.061% at 95% (the rule of three). Waiting longer inside the window buys no measurable safety on this data. Only finality does. The full table, with point estimates, is in [`results/risk_table.csv`](results/risk_table.csv).

### 3. "No result" verdicts are the opposite case

![Appeal timing: accepted vs no result](charts/appeal_timing_contrast.png)

There were about 82 LeaderTimeout and Undetermined decisions. Both appeals against them came late, at 1,240 s and 1,407 s, and both were leader appeals. One turned a LeaderTimeout into **Accepted** at 1,437 s. The change rate is about 60 times that of accepted verdicts: 1.2% (95% interval 0.03% to 6.6%) against 0.02%. The sample is two appeals, so the multiple is rough. The direction matters for a consumer all the same: a contract that refunds a request as "failed" on a LeaderTimeout can see the request succeed 24 minutes later. A leader appeal starts a new proposal round, which is plausibly worth trying late, while a validator appeal only re-checks an existing proposal.

### 4. Worst cases

| Case | Transaction | Seconds | What happened |
|---|---|---:|---|
| Latest appeal on an accepted verdict | `0x57d6360b…` | 972 | upheld; finalized 1,825 s after acceptance |
| Accepted verdict that did not survive (conservative reading) | `0xf766983f…` | 20 | appeal 6 s after acceptance; next decision a LeaderTimeout; finalized 1,812 s after that |
| Leader appeal on a LeaderTimeout verdict | `0x7a176222…` | 1,407 | new round **Accepted**; finalized 486 s later, so the window carried over |
| Leader appeal on a LeaderTimeout verdict | `0x04b4a690…` | 1,240 | new round timed out again; finalized 656 s later |
| Longest appeal vote | `0xa3f74fa3…` | 186 | accepted-to-finalized 1,993 s |
| Stalled appeal round, no decision event | `0x0d720050…` | 2,404 | three appeal validators never revealed; finality about 10 min late |
| Slowest ordinary finalization | | 2,390 | no appeal; finalized about 10 min after the window closed |

The vote record lists no overturn for `0xf766983f…`. Its next decision event was a LeaderTimeout, though, and one Bradbury appellant was paid back exactly 2.5× its bond (appeal-economics), which is what a successful appeal pays. Linking the two needs the per-transaction logs, which the collector fetches. Until then this study counts it as a change, which is the cautious choice.

### 5. Waiting costs

![Latency by tier](charts/tier_latency.png)

The fast lane costs 3 minutes more than acting on acceptance and saves about 27 minutes against finality. Appealed and otherwise unusual transactions finalized in a median of 1,844 s from submission (p90 1,971 s, max 2,421 s). A relay should time out at no less than three windows (5,400 s), not one.

### 6. How fast a change can happen (studionet)

The gas-simulator study's saved records include a forced overturn. On Studio's 30 s window:

| Record | First decision | Appeal round ends | New decision | Deadline after the last decision |
|---|---|---:|---:|---:|
| S07 validator appeal, flipped | Accepted at 0 s | 20.2 s (overturned) | Accepted at 44.7 s | 30 s (fresh window) |
| S08 leader appeal after Undetermined | Undetermined at 0 s | | Accepted at 38.7 s | 30 s (fresh window) |
| X_extra leader appeal after Undetermined | Undetermined at 0 s | | Accepted at 57.4 s | 30 s (fresh window) |
| S06 validator appeal, kept | Accepted at 0 s | 18.7 s (upheld) | | 15 s (paused and resumed; deadline at 33.4 s, Studio's own rule gives 31.4 s) |
| S09 leader appeal after Undetermined, failed | Undetermined at 0 s | | Undetermined at 33.1 s | 30 s (fresh, where Studio's failed-appeal rule would give 45.4 s; Bradbury carried a leader appeal's window over) |

So a result can be replaced within a minute of acceptance. That is why the fast lane requires that *no* appeal has been seen, and freezes anything already acted on the moment one appears.

### 7. What waiting cannot protect against

Everything above measures how appellants have behaved so far: mostly automated, mostly within seconds. An appellant who profits from reversing a particular verdict chooses the moment, and would appeal one second after a relay's fast-lane timer runs out. Waiting inside the window does nothing against that. What protects a *correct* verdict is the appeal jury: a fresh 7-validator panel, which a coordinated group needs **7.46% of all stake** to capture with a 1% chance on Bradbury's stake table ([jury-fairness](../jury-fairness/)). What protects against an *incorrect* verdict being overturned after you acted is not acting until finality. That is why every tier where a third party could profit from a reversal waits for `Finalized`, and the fast lane is limited to amounts whose total the consumer can afford to lose.

## Recommendations

### For DeFi protocols, bridges and relays (the policy)

| Tier | Use it for | Act when | Guards | Residual risk (Bradbury) |
|---|---|---|---|---|
| `T0_PROVISIONAL` | display, notifications marked provisional | `Accepted` | status Accepted, receipt success | up to 0.85% appealed later; 0.12% changed (planning) |
| `T1_FAST_REVERSIBLE` | small, reversible or capped effects (points, quotas, credits you can claw back) | `Accepted` + **180 s** | no appeal on the tx, none open upstream in the same contract, `decisionActive` with an unchanged `decisionId`, window known and ≥ 600 s, per-transaction and total unfinalized exposure caps | 0.097% appealed later; 0.014% changed (planning) |
| `T2_IRREVERSIBLE` (default) | settlement, liquidations, payouts, mints | `Finalized` (status 7, not just `resolutionAction: Finalize`) | receipt success; read state with `LATEST_FINAL` | 0 from consensus |
| `T3_BRIDGE` | releasing or minting on another chain | `Finalized`, plus the parent-chain assertion for withdrawals to Ethereum | as T2 | 0 from consensus |

The same rule applies to "no result" verdicts in every tier: **never act early on a LeaderTimeout or Undetermined** (for example by refunding the request as failed). Wait for `Finalized`.

**Concrete steps for an EVM consumer** (what `integrations/verdict-relay` can do with the JSON):
1. Load `settlement-policy.v1.json`. Default to `T2_IRREVERSIBLE`. Opt into `T1` per route, with the caps `maxValuePerTx` and `maxUnfinalizedExposure` set in the route's own asset.
2. Subscribe to the policy's `events` on `network.consensusMain`: `TransactionAccepted`, `AppealStarted`, `TransactionFinalized`, `TransactionLeaderTimeout` and `TransactionUndetermined`. Track every transaction of the recipient contract, not only your own, because of guard `NO_OPEN_APPEAL_UPSTREAM`.
3. Before acting, read `gen_getTransactionLifecycle`. Store `decisionId` at acceptance and require `decisionActive` with the same id, as the lifecycle page requires for any decision-scoped action.
4. Port `decide()` from `settlement/policy.py` (about 40 lines; `tests/test_policy.py` has 15 tests, 10 of them fast-lane cases).
5. If an `AppealStarted` arrives after a T0 or T1 action, freeze that effect, then keep or claw it back on the next decision. Hold and alert when nothing has finalized after `fallbacks.notFinalizedAfterSeconds`.
6. Treat the risk numbers as Bradbury's. On a network with a different window or appellant population, re-run this study with the collector.

### For the GenLayer team

1. **Return the appeal deadline from `gen_getTransactionLifecycle`.** consensus-timing already asked for this. Two points this study adds: Studio already exposes the deadline (`latestDecision.appealDeadline`), so it is feasible; and a relay needs the per-transaction deadline, which already includes appeal pauses and leader-appeal carry-overs, not just the window length. The documented lifecycle fields only show `resolutionAction: Finalize` once the window has passed, so a relay cannot set its timer from them.
2. **Add an upstream-appeal indicator**, for example a count of earlier, non-final transactions to the same recipient that have an appeal in progress. Without it, guard 2 means every relay has to index the whole contract's history.
3. **Publish confirmation guidance with numbers**, in the shape of the table in section 2: what `Accepted` + N means on each network, and that "no result" verdicts carry late risk.
4. **Emit an explicit "decision superseded" event** carrying the old and new `decisionId`, for both appeals and upstream recomputation. This study, and any relay, currently has to infer a change from the order of events.

## Method

- **Unit:** a verdict, meaning the first decision of a transaction. Time 0 is the block of that decision. Two cohorts: Accepted (4,938 decisions minus 5 not finalized at the scan = 4,933), and "no result" (73 LeaderTimeout transactions without rotation + 7 Undetermined + 2 appealed LeaderTimeouts = 82).
- **Events:** *challenged* = first `AppealStarted` (31 and 2; times from the appeal-window study's data file). *Changed* = the next decision differs from the verdict (1 and 1).
- **Survival:** Kaplan–Meier, with Greenwood intervals on the complementary log-log scale ([`settlement/survival.py`](settlement/survival.py)). There is no censoring before 1,801 s, as shown above.
- **Residual risk after waiting w:** P(appeal later | none by w) × P(change | appeal). Both factors come with exact (Clopper–Pearson) one-sided 95% bounds. The overturn factor has three settings: Bradbury (1 of 31), the retired deployment's scripted 60% as a stress value, and 1 (worst case).
- **Studio check:** decision and appeal timestamps from the monitoring clocks in the gas-simulator study's raw studionet records, compared with each record's `appealDeadline`.
- **Policy:** generated from the same numbers ([`settlement/policy.py`](settlement/policy.py)), validated against its JSON Schema in the tests. The fast-lane wait of 180 s is where 30 of 31 observed appeals had already been filed. It is a judgement, stated as one.

## Limits

- **One deployment, light load, 31 appeals.** The appellants were few and mostly automated. A mainnet with real money at stake will have more and later appellants, which pushes the curve right. Re-measure before relying on the fast lane anywhere else.
- **The adversarial case is outside what timing data can measure** (section 7). The fast lane's caps are the defence, not the 180 seconds.
- **Per-transaction data are not in this snapshot.** Appeal filing times are exact (to 1 s). The at-risk counts rely on published totals, and the "no result" denominator (82) is assembled from three published counts. The upstream-recomputation path (guard 2) is unmeasured on Bradbury: the collector counts it (`recomputed_without_own_appeal`).
- **The one Bradbury change is an inference** from a LeaderTimeout decision following an appeal. The collector would settle it.
- **The overturn rate per appeal rests on 1 event in 31** (95% upper 14.4%). The retired deployment's 60% comes from scripted tests and is used only as a stress value.
- The kit's appeal counts are not reconciled across studies (33 appeals here; 35 bond events in fee-split; three leader appeals in appeal-economics against two here). This study uses the appeal-window file throughout.
- Seconds are block timestamps (1 s resolution). Block counts are not a clock on this chain (consensus-timing).
- The studionet records are Studio's implementation with a 30 s window, not Bradbury.

## Reproduce

```bash
cd research/settlement-safety
pip install -r requirements.txt
./run_all.sh            # rebuilds data/inputs.json from the sibling studies, results/, policy/, charts/, then 33 tests
```

Runs offline in a few seconds. To extend it with per-transaction data:
1. Open [`collector/index.html`](collector/index.html) in a browser that can reach `rpc.testnet-chain.genlayer.com`. It calls only `eth_blockNumber`, `eth_getLogs` and `eth_getBlockByNumber`; `tests/test_collector_page.py` runs its script against a fake chain and checks that.
2. Choose Bradbury or the retired deployment.
3. Save the file as `data/collected/<deployment>.json`.
4. Run `./run_all.sh` again. `results/summary.json` then gains a `collected` section with exact cohorts and their coverage (block range, blocks timed, sampling mode).

## Files

- `settlement/inputs.py`: builds the provenance snapshot `data/inputs.json` from appeal-window, consensus-timing, full-history, appeal-economics, jury-fairness, formal-model and the gas-simulator studionet records.
- `settlement/survival.py`: Kaplan–Meier, Greenwood and log-log intervals, exact binomial bounds. `settlement/risk.py`: cohorts, residual-risk table, worst cases, Studio window check. `settlement/policy.py`: the policy JSON and `decide()`. `settlement/collected.py`: parses collector files. `settlement/charts.py`, `settlement/run.py`.
- `results/summary.json`, `results/risk_table.md`, `results/risk_table.csv`; `charts/*.png`; `policy/settlement-policy.v1.json` and its schema.
- `collector/index.html`: read-only per-transaction collector. `tests/`: 33 tests, including an end-to-end run of the collector under node.

---
Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
