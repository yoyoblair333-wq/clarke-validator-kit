# Optimistic Democracy as a checked state machine: a TLA+ model of GenLayer consensus, 31 million states explored, and Studio and Bradbury transaction paths replayed through it

> **Note for reviewers.** This is a model of the protocol as the public docs describe it, written to help harden it before mainnet, not a report of an attack: nothing here probes or disrupts any network, and every chain figure comes from public data. The counterexamples are short traces where the documented rules allow an unexpected state; several may already be handled in contract code that is not public, and each one says what would confirm or rule it out. If the team can confirm a rule or would like any wording changed, I will update this repository the same day.

**I wrote GenLayer's consensus protocol, as its docs describe it, as an executable TLA+ specification and had the TLC model checker explore every reachable state of one transaction at reduced committee sizes. Sixteen safety properties hold over 30.9 million states: a finalized result never changes, nothing can be appealed after finality, appeal committees are always fresh, and no transaction gets stuck. Seven properties fail, each with a short trace pointing to a question the docs leave open; the clearest is that a leader-timeout appeal leaves an even committee, which Bradbury shows three times on chain. Replayed through the model, 520 of 521 Studio and 4,932 of 4,935 Bradbury transactions are accepted; the three rejections include two leader appeals whose appeal window behaves differently from the finality page.****

Spec: [`spec/OptimisticDemocracy.tla`](spec/OptimisticDemocracy.tla) (478 lines, 18 actions, 25 variables, every action tagged with its doc source or a numbered assumption). Properties: [`spec/MC.tla`](spec/MC.tla). Trace replay: [`spec/TraceCheck.tla`](spec/TraceCheck.tla). Results: [`results/`](results/). Conformance data: [`data/conformance/`](data/conformance/). Sources: `genlayer-docs` at commit `264e880` (Nov 26, 2026), the consensus ABI and enums in `genlayer-js` 2.2.0, GenLayer Studio at `c940729` (for comparison only), and the event counts in this repository's earlier studies.

---

## Key numbers

| | |
|---|---:|
| Safety properties that hold (docs semantics, committees 3 → 5 → 7 from a pool of 8) | **16 of 16** |
| Distinct states explored for them (complete search, depth 84) | **30,897,488** |
| Properties with a counterexample | **7**, plus 1 liveness property that needs a keeper |
| Counterexamples that point to a real protocol question | **5** (2 more depend on one modelling assumption, 1 was a mis-stated property) |
| Clarifications that make the three committee-shape counterexamples disappear | **3** (checked: 1,074,627 states, no error) |
| Liveness (every transaction reaches Finalized or Canceled under fairness) | **holds** in the scope checked |
| Studio (studionet) transactions replayed / accepted by the model | **521 / 520** |
| Bradbury transactions in reconstructed path classes / accepted | **4,935 / 4,932** |
| Retired third deployment transactions in reconstructed classes / accepted | **28,292 / 23,797** |

## Why a formal model

GenLayer's earlier studies in this repository measured what the chain does one rule at a time: selection weights, the appeal window, the three-strike ban, slash timing. None of them can answer a question about *every* possible execution, such as "can anything ever change a finalized result?" or "is there a sequence of appeals that leaves a committee of one?". A model checker answers those exhaustively within a bounded scope, and when the answer is no it hands back the exact sequence of steps. TLA+ is the standard tool for this in distributed systems; it has been used at AWS, in Azure Cosmos DB and at MongoDB to check replication and consistency protocols, and it is a natural fit here because GenLayer's docs already describe consensus as an on-chain state machine with named statuses.

## The state machine

Reverse-engineered from the docs' status table (14 codes), the lifecycle diagrams on the "How GenLayer works", "Transaction execution", "Appeals" and "Finality" pages, the ABI's resolution sources (`ProposalHanging`, `CommitHanging`, `AppealRevealDeadline` and others) and its events.

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Proposing: activate (activator uniform, committee N, leader)
    Pending --> Canceled: cancel or expire
    Proposing --> Committing: leader proposes receipt
    Proposing --> LeaderTimeout: leader reports timeout / idle, no rotation left
    Proposing --> Proposing: idle leader rotated (funded rotation left)
    Committing --> Committing: idle member replaced by a fresh validator
    Committing --> LeaderRevealing: all committed
    LeaderRevealing --> Revealing: leader reveals data and keys
    LeaderRevealing --> Proposing: idle leader rotated
    Revealing --> Accepted: agree majority
    Revealing --> ValidatorsTimeout: timeout majority
    Revealing --> Proposing: disagree or no majority, rotation left
    Revealing --> Undetermined: disagree or no majority, none left
    state "appeal window open (counts down only here)" as W {
        Accepted
        ValidatorsTimeout
        LeaderTimeout
        Undetermined
    }
    Accepted --> AppealCommitting: validator appeal, N+2 fresh
    ValidatorsTimeout --> AppealCommitting: validator appeal, N+2 fresh
    AppealCommitting --> AppealRevealing: all committed
    AppealRevealing --> Accepted: same majority (window resumes)
    AppealRevealing --> ValidatorsTimeout: same majority (window resumes)
    AppealRevealing --> Proposing: overturned, recompute with 2N+1
    Undetermined --> Proposing: leader appeal, drop leader, grow to 2N+1
    LeaderTimeout --> Proposing: leader appeal, same committee minus leader
    Accepted --> Finalized: window elapsed, anyone finalizes
    ValidatorsTimeout --> Finalized
    LeaderTimeout --> Finalized
    Undetermined --> Finalized
    Finalized --> [*]
    Canceled --> [*]
```

What the model tracks for one transaction: status, committee, leader, activator, committed and revealed votes, every validator that has sat on any committee of the transaction, every validator that has led it, funded rotations left, the active decision and the proposal it rests on, appeal-window ticks left, idleness strikes per validator (including strikes collected on other transactions in the same epoch), and counters for rounds and appeals. Votes are free choices; the model does not assume validators are honest. Committees are scaled down (first round 3, appeal 5, expanded round 7, the docs' 5 → 7 → 11 written as N, N+2, 2N+1) so that TLC can visit every state.

## Properties checked

Configurations are in [`spec/`](spec/), logs in [`results/`](results/), and the parsed verdicts in [`results/model_checking.json`](results/model_checking.json).

**Hold** (configuration `MC_safety.cfg`, docs semantics, pool of 8, first committee 3, one funded rotation, one idle-member replacement; 30,897,488 distinct states, 22 minutes on 2 cores):

| Property | Meaning |
|---|---|
| `A01_FinalIsStable` | A finalized transaction never changes status, decision or result again. |
| `A02_NoAppealAfterFinality` | No appeal of any kind can be filed after Finalized or Canceled. |
| `A03_NoAppealAfterWindow` | Every appeal is filed from a decided status with window time left. |
| `A04_WindowPausedDuringAppeal` | The window does not count down while an appeal committee votes. |
| `A05_AppealCommitteeFresh` | Every validator-appeal committee is disjoint from every validator that has served on the transaction. |
| `P11_AppealCommitteeDisjoint` | Same, checked as a state invariant against the appealed committee. |
| `A06_NewLeaderNeverLedBefore` | No validator leads the same transaction twice. |
| `A09_FinalizeOnlyAfterWindow` | Finalization happens only after the window has run out. |
| `A10_FailedAppealKeepsDecision` | A failed validator appeal restores exactly the decision it challenged. |
| `A11_FullWindowPerDecision` | Each new decision from a proposal round opens a full window. |
| `P00_NeverStuck` | In every non-terminal state some protocol step (a vote, a deadline, a finalize) can fire: no deadlock. |
| `P01_LeaderInCommittee` | The leader is always a member of the committee it leads. |
| `P08_FinalHasDecision`, `P09_DecidedHasDecision`, `P10_AppealHasSubject`, `TypeOK` | Bookkeeping: every final or decided state has a matching recorded decision; an appeal round always has a decision under appeal. |

**Liveness** (`MC_live3.cfg`: first committee 3, pool of 7, no idle replacements, 1,163,516 states; and `MC_live.cfg`: one-seat first committee, pool of 6, one replacement, 33,666 states). In both scopes, under weak fairness on the protocol's deadline-driven steps, meaning someone eventually calls every permissionless timeout and finalize action, **every transaction reaches Finalized or Canceled**, and every decided transaction eventually leaves the decided state. Appeals, cancellation and strikes from other transactions are never forced, so an adversary may appeal as often as the rules allow. In the same scope no behaviour starts more than **5** proposal rounds or files more than **3** appeals (`MC_bound_rounds.cfg`, `MC_bound_appeals.cfg`): the number of rounds is bounded because every rotation needs a validator that has not led yet and every appeal consumes fresh validators or a leader, and the pool is finite.

## Counterexamples

Each trace below is TLC's shortest; the full traces are in the logs. Model scale first, then what it means at the docs' sizes.

**1. The leader is also a voter (`P03`, 3 states). Modelling: the property was wrong, not the protocol.** The property "no validator is both leader and validator in a round" fails at the first proposal. The docs are explicit that the leader "is part of the committee", runs both paths and votes, which "keeps the voting set odd in a normal round". I kept the trace as a check that the model encodes this, and replaced the property with the two the docs actually promise: the activator never leads (2 below) and the voting set is odd (3 below).

**2. The activator can become the leader after a rotation (`P02`, 3 states). Real question; the docs are silent.** Validator 2 is the activator and also drawn into the committee; validator 1 is chosen as leader, which respects the documented exclusion. Validator 1 goes idle, the timeout rotates the leadership within the committee, and validator 2, the activator, now leads. The docs say the activator "is excluded from the leader selection when it is also in the selected committee", which can be read as applying to the first choice only or to every choice. Excluding it from every choice (`ExcludeActivatorAlways`) removes the trace.

**3. A leader-timeout appeal leaves an even committee (`P04`, 5 states). Matches the chain.** Committee {1, 2, 3}, leader 1 reports a timeout, someone files a leader appeal. The docs: "the protocol keeps the committee, removes the timed-out leader, and selects a new leader from the remaining members." The new round votes with two members, an even set, so a 1–1 split has no majority. At the docs' sizes this is a four-validator round. **Bradbury has exactly such rounds:** the [full-history scan](../full-history/) records three proposals with 4 validators, and the [appeal-economics study](../appeal-economics/) counts three leader appeals. GenLayer Studio's code does not do this: it adds a fresh validator back after removing the timed-out leader (`add_new_validator` in `backend/consensus/base.py`), which keeps the set odd.

**4. Repeated leader-timeout appeals shrink the committee to one (`P05`, 11 states). Follows from the docs; not seen on chain.** Leader 1 times out, appeal, committee {2, 3}; leader 2 times out, appeal, committee {3}; validator 3 proposes, votes agree alone, and the transaction is Accepted on one vote. At the docs' sizes it takes four leader-timeout appeals to go from 5 to 1. Each step needs a leader that reports a timeout (honestly, on a contract that genuinely runs long, or deliberately) and an appellant who pays the charge. The overview page says "Further appeals use larger committees", which this path contradicts. No Bradbury transaction in the scans had more than one leader appeal, so this is unobserved, not disproved. The same Studio rule that fixes 3 fixes this one.

With the activator excluded from every leader choice and a fresh validator added on each leader-timeout appeal, counterexamples 2, 3 and 4 all disappear (`MC_fixes.cfg`: 1,074,627 states, no error).

**5. A validator banned mid-transaction keeps voting (`A08`, 7 states). Consistent with the chain.** Validator 1 is seated and leads; it collects three strikes on other transactions in the same epoch, which bans it; it then commits its vote here as normal. The slashing page says a ban "temporarily excludes a validator" and that quarantine and judicial restrictions "prevent new selection"; it does not say what happens to seats already held. On the chain, the [three-strikes study](../three-strikes/) found banned validators on three deployments kept collecting strikes in the epoch of their ban, which means they still held duties, so this trace probably reflects the real protocol. Whether that is intended is the question.

**6. A banned validator can be rotated in as leader (`A12`, 6 states). Same family, depends on rotation rules.** Validator 2 sits on the committee, is banned by strikes elsewhere, and the idle leader's timeout rotates the leadership to it. Docs silent.

**7. A banned validator is carried into the recomputation round after a successful appeal (`A07`, 19 states). Depends on my assumption A11.** A validator in the original committee is banned while the appeal is voting; the appeal overturns the result; the recomputation committee (original members minus the leader, plus the appeal committee) includes it. The docs do not say how the recomputation committee is formed, so this trace is only as real as that assumption, but it shows the question needs an answer.

**8. Without a finalizer nothing finalizes (`L01` under `SpecNoFinalizer`, a 9-state lasso). Expected.** A transaction reaches LeaderTimeout, the window runs out, and it stays there forever because no one calls finalize. Finality depends on a keeper, as the [network keeper roles](https://docs.genlayer.com/validators/network-keeper-roles) page says (validator nodes finalize, the Foundation runs a backstop, and finalization pays no reward). On Bradbury someone finalizes 11 to 17 seconds after the window closes ([consensus-timing](../consensus-timing/)).

## Model against the chain

The model is only useful if real executions are among its behaviours. [`spec/TraceCheck.tla`](spec/TraceCheck.tla) constrains the model to behaviours whose visible status changes equal an observed sequence; TLC then reports whether any behaviour produces the whole sequence (accepted) or none does (rejected). These runs use the docs' real committee sizes (5, 7, 11, pool of 12).

**Data.**
- **Studio (studionet), 521 transactions:** every studionet transaction hash recorded in this repository's earlier studies was read back with `eth_getTransactionByHash` (read-only), and the 521 with a consensus history were kept. Each record carries the status log of every consensus round. These are the Studio implementation's logs, not chain events. One compact line per transaction is in [`data/conformance/studionet_transactions.jsonl`](data/conformance/studionet_transactions.jsonl).
- **Bradbury and the retired third deployment ("d3"):** the public chain RPC was not reachable from the machine this study ran on, and earlier scans here published counts, not raw logs. I therefore rebuilt **path classes** from the published counts, each citing the study and number it rests on ([`chain_classes.json`](data/conformance/chain_classes.json)). They cover 4,935 of Bradbury's 4,988 scanned transactions; the other 53 (rotations, replacements, unfinalized) were not published in a form that gives their full sequence. Two d3 classes are ambiguous and are checked under both readings.

Results ([`results/conformance.json`](results/conformance.json), [`results/conformance_summary.json`](results/conformance_summary.json)):

| Source | Path classes | Accepted | Rejected | Transactions accepted |
|---|---:|---:|---:|---:|
| Studio | 15 | 14 | 1 | **520 of 521** |
| Bradbury | 7 | 4 | 3 | **4,932 of 4,935** |
| Retired deployment | 2 | 1 | 1 | 23,797 of 28,292 |

Accepted Bradbury classes include all 4,829 ordinary transactions, 73 leader timeouts, 29 upheld validator appeals and the one appeal followed by a leader timeout. Accepted Studio classes include rotations up to three, Undetermined, ValidatorsTimeout, a successful leader appeal after Undetermined and a failed one, and a failed validator appeal.

**Every rejected sequence, and what it says.** For each rejection the checker re-ran the trace with one assumption changed at a time, to see which change would admit it.

| Class | Transactions | What was observed | Admitted by | Reading |
|---|---:|---|---|---|
| B6, B7 (Bradbury) | 1 + 1 | Leader timeout, leader appeal filed 1,407 s and 1,240 s into the window, new round decided, then finalized 486 s and 656 s after that new decision | keeping the remaining window after a leader appeal | **Docs and chain differ.** The finality page says the window "starts after a decided outcome such as Accepted, Undetermined, ValidatorsTimeout, or LeaderTimeout", which gives the new decision a full window. On Bradbury both finalized well inside one; the window carried over. The [appeal-window study](../appeal-window/) noted the timing; the model shows no reading of the docs produces it. |
| B5 (Bradbury) | 1 | Validator appeal on an accepted result; three appeal validators committed and never revealed; no decision event; finalized | nothing | **Docs gap.** The ABI has `AppealCommitHanging` and `AppealRevealDeadline` resolution sources, so a stalled appeal round has an outcome, but no doc says what it is or which event records it. The chain finalized without re-emitting a decision. |
| D2 (d3) | 4,495 | One leader timeout, then cancelled | nothing | **Docs and chain differ (retired contracts).** The docs show cancellation from Pending only. These transactions were cancelled after activation. The deployment ran older contracts, so this may no longer apply. |
| D1 (d3) | 23,797 | Three `TransactionLeaderTimeout` events, then finalized | the rotation reading only | **Event semantics.** Three LeaderTimeout *decisions* in a row are impossible without appeals in between (there were only 648 appeals on that deployment). The sequence fits only if the first two events mark idle-leader rotations. The event name does not tell a rotation from a decision. |
| S14 (Studio) | 1 | Successful validator appeal, then `PENDING` before the new proposal | recomputation re-entering Pending | **Implementation detail.** Studio sends an overturned transaction back through Pending; the docs' diagram goes straight to a new proposal round. Harmless. |

## Recommendations for the protocol team

1. **Refill the committee on a leader-timeout appeal**, as Studio already does, or state a minimum committee size. This keeps the voting set odd, as the roles page promises, and closes the shrink-to-one path (counterexamples 3 and 4). The three four-validator rounds on Bradbury show the current rule in action.
2. **Say whether the activator is excluded from leadership after rotations and appeals**, not only at activation (counterexample 2).
3. **Specify what a ban does to seats already held**: whether a banned validator still commits and reveals, can be rotated in as leader, or is carried into a recomputation committee (counterexamples 5 to 7). One sentence on the slashing page would settle it.
4. **Document the window after a leader appeal.** Bradbury carries the remaining time over; the finality page implies a fresh one. Applications that wait for finality need to know which.
5. **Document the outcome of a stalled appeal round** (`AppealCommitHanging`, `AppealRevealDeadline`) and emit a decision event when it restores the original decision (B5).
6. **Distinguish idle-leader rotation from a LeaderTimeout decision in events**, for example with a reason field. Indexers, explorers and studies like this one currently have to guess (D1).
7. **State the majority threshold as a number** (I assumed more than half of the seats, with non-revealers counted as seats) and the recomputation-committee rule (I assumed original minus leader plus appeal committee, 5 + 7 − 1 = 11).
8. **Adopt an executable spec as a conformance test.** The trace checker here takes any status sequence. Run Studio's and the node's test transactions through a spec like this one in CI, and a docs change, a contract upgrade or a Studio change that drifts from the others shows up as a rejected trace rather than as a surprise on testnet.

## Assumptions (where the docs are silent)

Every one of these is marked `A#n` in the spec, next to the action it shapes.

| # | Assumption | Effect if wrong |
|---|---|---|
| A1 | Stake weights are not modelled: any committee of the right size can be drawn. Validators are interchangeable before activation. | None on the properties here; weights change probabilities, not reachability. |
| A2 | Cancellation only from Pending (docs diagram), including the insufficient-validators case. | D2 is rejected because of this. |
| A3 | A rotation picks a committee member that has not led this transaction. | Studio instead brings in a validator new to the transaction as leader (`add_new_validator`), which would also remove counterexample 2. |
| A4 | An idle leader with no funded rotation left ends the round in LeaderTimeout. | Paths through `ProposalHanging` would differ. |
| A5 | Votes are free choices; no honesty assumption. | Properties are stronger than with honest voters. |
| A6 | An idle committer is replaced by a validator new to the transaction if one exists, else counted as not voted; either way it gets a strike. An idle leader in the commit phase is replaced and its replacement leads. | Replacement source and leadership hand-over are not documented. |
| A7 | Appeal rounds have no leader-reveal phase. | Cosmetic. |
| A8 | A majority is more than half of the seats; committed-but-unrevealed members count as seats. | Thresholds would move counterexample 4's last step. |
| A9 | Each decision opens a full window (docs); variant: a leader appeal keeps the remaining time. | B6 and B7 decide between these. |
| A10 | No window reduction after a failed appeal (consistent with Bradbury's timing). | A reduction would not change any property here. |
| A11 | Recomputation committee = original committee minus its leader plus the appeal committee. | Counterexample 7 depends on it. |
| A12 | The appellant's funding pays for a fresh set of rotations in the new round. | Affects only how many rounds an appeal buys. |
| A13 | An appeal is not permitted when too few fresh validators remain. | Bounds rounds; matches `AppealRoundNotPermitted` and `SelectionDepleted`. |
| A14 | Keepers: someone eventually calls every deadline action and finalize. | Liveness rests on it (counterexample 8). |
| A15 | Variant only: an overturned decision re-enters Pending (Studio). | S14. |

Scope also leaves out, deliberately: other transactions in the same contract queue and recomputation of dependent transactions, deterministic-violation tribunals, fees and bonds, epoch boundaries (strikes never reset inside one transaction's life), and the contents of results (a proposal is an id, so "the result never changes" is checked as "the decision and its proposal never change").

## Reductions (why the state space is exact, not sampled)

To make a complete search feasible on a laptop I removed symmetry by hand. Each reduction keeps one representative of a set of states that differ only by which interchangeable validator plays which role: activation always seats the lowest-numbered eligible validators and tries one activator inside and one outside the committee; fresh validators are drawn lowest-numbered first; members commit in id order; votes are kept as counts; and the tally picks how many of each committed vote were revealed before the deadline instead of interleaving reveals. Validators become distinguishable only through their history, which the model tracks, so none of these drops a distinguishable behaviour of the property in question. The strike-tracking runs use the same reductions with strikes switched on.

## Reproduce

Needs Java 11+, Python 3.10+, pytest, and `tla2tools.jar` (this study used the TLA+ tools build `2026.12.03.193208`, SHA-256 `05d74114…f32fe`, from the `tlaplus/tlaplus` GitHub releases).

```bash
cd research/formal-model
export TLA2TOOLS=/path/to/tla2tools.jar
scripts/run_checks.sh MC_P03.cfg MC_P04.cfg MC_P05.cfg MC_live.cfg   # seconds each
scripts/run_checks.sh MC_live3.cfg                                    # ~2 min
scripts/run_checks.sh MC_safety.cfg                                   # ~22 min, 2 cores, 5 GB heap
python3 scripts/check_traces.py                                       # replay all 26 sequences, ~15 min
python3 scripts/summarize.py                                          # results/*.json
TLA2TOOLS=$TLA2TOOLS python3 -m pytest -q tests                       # 13 tests
```

To rebuild the Studio traces from scratch, list hashes in a file and run `xargs -P 2 -I{} scripts/fetch_studionet_tx.sh {} raw/ < hashes.txt`, then `python3 scripts/build_traces.py --studionet raw/`. To replay your own sequence, add it to `data/conformance/traces.json` with the labels used in `TraceCheck.tla`.

## Limits

- **This is a model of the docs, not of the contracts.** The consensus contracts' source is not public. Where the docs are silent I made the assumptions above; a different choice can make a counterexample disappear or a new one appear.
- **Bounded scope.** Safety is exhaustive for committees of 3/5/7 drawn from 8 validators, one funded rotation and one idle replacement; liveness for committees of 3/5/7 from 7 (no replacements) and 1/3/3 from 6; the round bounds for the latter. Bugs that need more validators, rotations or replacements than that are not ruled out. The docs-scale conformance runs use 5/7/11 from 12.
- **Chain sequences are reconstructions.** Bradbury and d3 path classes are built from counts published in earlier studies, not from raw event logs, because the chain RPC was not reachable here. They cover 4,935 of 4,988 Bradbury transactions and only the two largest d3 failure modes. Each class cites its evidence; the leader-appeal timings (B6, B7) are converted to 100-second ticks of an 1,800-second window.
- **Studio is not the chain.** The 521 Studio transactions test the model against GenLayer's reference implementation, which differs from the contracts in places (S14, the leader-timeout committee).
- **One transaction at a time.** Queue order, dependent-transaction recomputation and cross-transaction effects are outside the model, except strikes injected from other transactions.
- **Counterexamples are possibilities, not incidents.** None of them was observed as an attack. Counterexample 3 matches three Bradbury rounds; 4 to 7 have not been observed.
- The "fresh window" property `A11` holds by construction of assumption A9 in the docs reading; B6 and B7 are evidence against that reading, not against the property's check.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
