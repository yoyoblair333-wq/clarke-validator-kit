# Pre-registration: a model-checked state machine of one Clarke governance proposal

Written 5 Dec 2026, before any TLC run. The model (`model/GovLifecycle.tla`) had been parsed with SANY (syntax and level checking only); TLC had not been run on it. The machine-readable plan, with every run, its constants and its predicted outcome, is `prereg.json`. The run script (`scripts/run_tlc.py`) and the source inventory (`scripts/abi_inventory.py`, `data/abi_inventory.json`, `data/sources.json`) are committed in the same commit. SHA-256 of this file, `prereg.json` and the model is in `PREREGISTRATION.sha256`.

## Question

Clarke's governance stack is deployed with production windows and is owned by the deployer; the handoff to governance is "not before epoch 5" (`clarke/README.md:72`) and "planned and not done" (`:86–88`). Before the handoff, does the lifecycle of a proposal, together with the Security Council actions that act on it and the governance clock's freeze, have the properties a validator voting on Clarke would assume? Where it needs an assumption that the ABI and the README do not state, the gap is the result: a question for the handoff review, with the trace that shows why it matters.

## Sources (pinned) and how each claim is labelled

| label | source | what it can tell us |
|---|---|---|
| **[ABI]** | `github.com/genlayerlabs/genlayer-networks` @ `f1f0c92`, `clarke/abi/governance/` (13 artifacts, release `genlayer-consensus@02d00d1`) | function, error and event names and types; struct fields. No NatSpec, no bodies. |
| **[POC]** | `github.com/genlayerlabs/genlayer-consensus-governance` @ `7267ca9`, `src/` | how the official proof-of-concept UI reads and explains the contracts, including comments that describe contract behaviour |
| **[RM]** | the same repository's `README.md` | one-line feature descriptions |
| **[A-n]** | assumption | stated below with the reason it is needed |

The contract source (`genlayerlabs/genlayer-consensus`) is private. Nothing here is a claim about the contract code; every guard is an inference from one of the labelled sources. Where the sources are silent, the model allows **both** behaviours. A property that holds then holds for either reading; a property that fails names the reading it depends on.

The 13 artifacts contain 304 functions, 283 errors and 112 events in total (per artifact in `data/abi_inventory.json`).

## The state machine

Fourteen proposal states, in the order of `STATE_NAMES` (`src/lib/governance.ts:21`) and the `uint8` returned by `GovernanceVoting.state(uint256)` [ABI]: Pending, Active, Defeated, Succeeded, Veto Window, Vetoed, Risk Review, Timelock, Queued, Executed, Execution Failed, Expired, Voided, Spam. The model uses the same names without spaces (`ExecFailed` for Execution Failed).

**Terminal** (as the backlog defines it): Defeated, Vetoed, Executed, Execution Failed, Expired, Voided, Spam.

**Time.** `t` is governance time: unfrozen seconds since creation. The POC computes every window from unfrozen offsets (`governance.ts:615–620`; `ProposalPage.tsx` "Approval offsets are unfrozen seconds from creation"). `w` is wall time. A freeze or maintenance stops `t`, not `w` (POC `CouncilPage.tsx` maintenance note: "Governance timing is stopped"). State changes that the chain derives from the clock (`state()` is a view) happen at the tick their deadline is reached; state changes that need a transaction are separate, optional actions.

### Action-to-ABI map

| model action | ABI function | effect in the model | source of the effect |
|---|---|---|---|
| `DOpen` | `effectiveVoteStart(uint256)` (view) | Pending → Active at the end of preparation | ABI field `proposalRules.preparation` |
| `DClose` | `proposalDeadline(uint256)` (view) | Active → Defeated or Succeeded at vote end | ABI; POC `voteVerdict` |
| `LateVote` | `castVote`, event `VoteEndExtended(id,newVoteEnd,newVoteEndOffset)` | a vote in the last `lateQuorumWindow` moves vote end to at most now + extension | ABI; count bound is A-4 |
| `Settle` | `settle(uint256)` | Succeeded → Veto Window, or straight past it if the window already closed | POC `proposalNextAction(3)` "Settle and enter post-vote review"; window anchor is A-12 |
| `DVetoEnd` | (view) | Veto Window → Risk Review if the class requires it, else Timelock | POC `ProposalPage.tsx` timeline |
| `Veto` | `veto(uint256,uint8,bytes32)` | Veto Window → Vetoed | ABI; POC |
| `ExtendVeto` | `extendVetoWindow(uint256)` | the window closes at vote end + `extendedVetoWindow` | ABI; POC `vetoClose` comment |
| `Override` | `overrideVeto(uint256)`, event `VetoOverridden` | Vetoed → a fresh Veto Window, or on to Risk Review / Timelock | ABI; target state is A-8 |
| `GLFApprove` | `approveRiskReview(uint256)` | Risk Review → Timelock, ETA a full review window out | POC role note |
| `DRRExpire` | (view) | Risk Review → Expired at anchor + `reviewWindow` | POC comment "_postVoteState expires the proposal at anchor + reviewWindow" |
| `DTLEnd` | `executionEta(uint256)` (view) | Timelock → Queued at the ETA; deadline = ETA + `executionWindow` | ABI |
| `Execute` | `execute(uint256)` | Queued (or Execution Failed with `retryAllowed`) → Executed, or a caught failure | ABI `ProposalExecuted`, `ProposalExecutionFailed(id,retryAllowed)`; POC `TransactionButton.tsx:19–28`; A-9 |
| `DQExpire` | `executionDeadline(uint256)` (view); `expire(uint256)` records it | Queued → Expired at the deadline | POC shows state 11 before `expire()` is sent |
| `MechVoid` | event `ProposalVoided(id, mechanical=true)` | a live post-vote state → Voided | ABI `postVote.mechanicallyVoided`, `maskCheckedAtSucceeded`; trigger is A-10 |
| `Create(k)` | `SecurityCouncil.createAction(uint8,bytes,uint48)` | opens a council action of type k | ABI; POC |
| `CSpam` | `executeAction` → `designateSpam(uint256)` | Pending → Spam | POC `governance.ts:30–43` |
| `CVoid` | `executeAction` → `voidProposal(uint256)` | Active → Voided | POC |
| `CRaise` | `executeAction` → `raiseClass(uint256,uint8)`, event `ClassRaised` | a stricter class; preparation restarts | ABI `NotStricter`, `postVote.prepRestartOffset`; A-11 |
| `CRR` | `executeAction` (council Risk Review approval) | Risk Review → Timelock, or an earlier ETA in Timelock | POC; ABI `EtaImmutable`; A-13 |
| `CDrop` | — | the open action lapses, goes stale or its execution reverts | ABI `ActionExpired`, `StaleRoster` |
| `FreezeStart(k)` | `GovernanceClock.freeze(uint8)` | stops `t` for min(cap, budget left) | ABI `SOFT_CAP`, `HARD_CAP`, `WINDOW_BUDGET`; POC hint; A-6 |
| `Unfreeze` | `unfreeze()` | ends the freeze | ABI |
| `MaintOn` / `MaintOff` | `beginMaintenance()` / `endMaintenance()` | stops / restarts `t` | ABI; POC note; A-7 |
| `Tick` | — | `w` + 1; `t` + 1 unless stopped | — |

### Guard-to-error map

| guard in the model | revert error it stands for | where the error is declared |
|---|---|---|
| `CSpam`, `CRaise` need Pending at **execution** | `WrongState(uint8)` | GovernanceVoting, GovernancePostVoteLib |
| `CVoid` needs Active at **execution** | `WrongState(uint8)` | GovernanceVoting |
| `CRaise` needs a strictly stricter class | `NotStricter(uint8)` | GovernanceVoting, GovernancePostVoteLib |
| `Create("RR")` needs Risk Review or Timelock at **creation** | `NoActiveIncident()` | SecurityCouncil |
| `CRR` needs the same incident at execution (A-5) | `IncidentMismatch(bytes32)` | SecurityCouncil |
| `CRR` in Timelock only once | `EtaImmutable()` | GovernanceVoting, GovernancePostVoteLib |
| `CDrop` | `ActionExpired(uint48)`, `StaleRoster(uint64,uint64)` | SecurityCouncil |
| `Veto` only in an open Veto Window | `WrongState(uint8)` | GovernanceVoting |
| `Veto` ground not reused | `GroundAlreadyUsed(uint8)` | GovernanceVoting |
| `Veto` role, rationale (not modelled as state) | `OnlyGLFSigner()`, `EmptyRationale()` | GovernanceVoting |
| `ExtendVeto` once, while open | `AlreadyExtended()`, `ExtendWindowClosed()` | GovernanceVoting |
| `ExtendVeto` two distinct members (not modelled as state) | `SameExtender()`, `OnlyGLFMember()` | GovernanceVoting |
| `GLFApprove` only in Risk Review | `WrongState(uint8)` | GovernanceVoting |
| `Execute` only in Queued, or Execution Failed with retry | `WrongState(uint8)` | GovernanceVoting |
| every GovernanceVoting write while the clock is stopped (A-2) | `Frozen()` | GovernanceVoting |
| `FreezeStart`: no freeze active | `FreezeAlreadyActive()` | GovernanceClock |
| `FreezeStart("hard")`: cooldown since the last hard freeze | `HardFreezeCooldown()` | GovernanceClock |
| `FreezeStart`: budget left | `WindowBudgetExhausted()` | GovernanceClock |
| `Unfreeze`: a freeze is active | `NoActiveFreeze()` | GovernanceClock |
| `MaintOn` / `MaintOff` | `MaintenanceAlreadyActive()`, `NoActiveMaintenance()`, `NotVotingPower()` | GovernanceClock |

`verify.py` checks that every function, error and event named in these two tables is present in the pinned ABI inventory.

### Assumptions (every one is a candidate handoff question)

| id | assumption | why it is needed | source it rests on |
|---|---|---|---|
| A-1 | One proposal in isolation; at most one open council action; approval to threshold is abstracted into the gap between creation and execution | scope | ABI `thresholds()` |
| A-2 | Every GovernanceVoting write reverts `Frozen()` while the clock is stopped; council executions and mechanical voiding are not blocked | the ABI declares `Frozen()` but not which functions raise it | ABI error name; over-approximation for the council |
| A-3 | A keeper calls `settle` within `SettleDelay` unfrozen ticks of vote end (`-1` = nobody does) | Succeeded is left only by a transaction (POC `proposalNextAction(3)`); no keeper is stated | POC |
| A-4 | At most `MaxLateExt` late-quorum extensions (1 in the base run) | the ABI has `lateQuorumWindow` and `VoteEndExtended` but no count or cap | ABI |
| A-5 | `executeAction` re-checks a Risk Review action's incident at execution | the POC says Risk Review is checked at creation; `IncidentMismatch` exists but its scope is not stated | ABI error name; POC `errorMessage` text |
| A-6 | The freeze budget is a rolling window of `Period` wall seconds; a freeze lasts min(cap, budget left) | the ABI exposes the amount (`WINDOW_BUDGET`) and the use (`windowFrozenSeconds`) but not the window length | POC `freezeBudget` hint ("rolling allowance"); ABI `Frozen(kind,start,effectiveCapEnd)` |
| A-7 | Maintenance stops governance time and has no cap | POC says timing is stopped; the ABI has no maintenance cap or duration getter | POC note; ABI |
| A-8 | After `overrideVeto` the proposal gets a fresh Veto Window **or** goes on to Risk Review / Timelock (both allowed) | not stated | ABI `overrideVeto`, `overrideCount`, `overriddenAtOffset`; four grounds suggest repeat vetoes |
| A-9 | After a caught execution failure with `retryAllowed`, the proposal is Queued **or** Execution Failed (both allowed); without it, Execution Failed is final | the POC says both ("stays Queued"; state 10 with a "Retry execution" button) | POC |
| A-10 | A mechanical void can hit any live post-vote state | trigger not stated | ABI event and fields |
| A-11 | A stricter class may add Risk Review, never remove it | not stated | ABI `isAtLeastAsStrict` (ClassRegistry), `NotStricter` |
| A-12 | The veto window is anchored at vote end, not at settle | the POC computes `vetoClose = voteEnd + window` | POC `ProposalPage.tsx` |
| A-13 | GLF approval sets ETA = anchor + max(reviewWindow, classTimelock); council approval sets ETA = max(now, anchor + classTimelock) and may shorten a GLF ETA once | POC: the GLF "sets the ETA a full review window out; the council … executes sooner" | POC role note; ABI `EtaImmutable` |
| A-14 | All windows are scaled to 1–2 ticks | state-space size | the properties compare orders and sums, not magnitudes |

## Properties (frozen)

| id | statement | TLA+ |
|---|---|---|
| **P1** | every proposal reaches a terminal state within a bounded number of clock steps, freezes included | `P1u`: governance time to the first terminal state ≤ `UBound`; `P1w`: wall time ≤ `WBound`; `P1b`: a terminal state is never left |
| **P2** | no council action takes effect outside the state it requires (`governance.ts:38–41`) | `P2`: the state each effective action acted on is in `Req[type]` |
| **P3** | an executed proposal passed through Timelock and was never Vetoed | `P3a`: visited Timelock and executed at least `classTimelock` after its anchor; `P3b`: never Vetoed |
| **P4** | a freeze cannot extend any window beyond the freeze budget | `P4`: frozen wall ticks inside one state ≤ `Budget`; `P4m`: the same counting maintenance; `ClockBudget`: the clock's own rolling sum ≤ `Budget` |
| **P5** | Succeeded is transient | `P5`: wall time in Succeeded ≤ `SettleDelay + Budget` |
| X1 (exploratory) | the GLF had at least one open, unfrozen tick of Veto Window before the proposal executed | `X1` |

`UBound = (MaxClass+1)·Prep + Vote + MaxLateExt·LateExt + max(max(VetoW,VetoExtW) + max(ReviewW,TL) + ExecW, SettleDelay)`; `WBound = UBound + Budget`, valid while the whole life fits in one budget window (`UBound + Budget ≤ Period`). Base constants give `UBound = 10`, `WBound = 12`.

**A note on P5's premise.** The backlog cites the POC test for "can still fail at settle". At `7267ca9` that sentence (`governance.test.ts:78–79`) is about the **election** state Succeeded (`ELECTION_STATE_NAMES[4]`), not the proposal state. For proposals the POC says only that Succeeded is left by `settle` (`proposalNextAction(3)`). P5 is therefore checked as stated for the proposal state, and the citation is corrected in the results.

## Runs and predictions

Base constants: `Prep 1, Vote 2, LQW 1, LateExt 1, MaxLateExt 1, VetoW 1, VetoExtW 2, ReviewW 2, TL 1, ExecW 1, SettleDelay 1, MaxClass 1, NumGrounds 2, MaxOverride 1, SoftCap 1, HardCap 2, Budget 2, Period 12, HardCooldown 2, Horizon 14`; override, timelock, bounded freeze and the incident re-check on; maintenance off.

| run | change from base | checked | predicted |
|---|---|---|---|
| R01 | — | TypeOK, P1u, P1w, P2, P3a, P4, P5, ClockBudget | all hold |
| R02 | — | P1b | **violation**: override revives Vetoed, retry revives Execution Failed |
| R03 | — | P1b except those two documented exits | holds |
| R04 | — | P3b | **violation**: vetoed, overridden, executed |
| R05 | — | X1 | **violation**: settle at the moment the window closes skips the GLF's window |
| R06 | override off | P3 | holds |
| R07 | no keeper (`SettleDelay = -1`), bound kept at 1 | P5 | **violation** |
| R08 | no keeper | P1u | **violation** |
| R09 | `MaxLateExt = 3`, bound kept at 1 | P1u | **violation** |
| R10 | `Budget 1, Period 2, Vote 3, caps 1` | P4 | **violation**: a window longer than the budget period is frozen once per period |
| R11 | maintenance on | P4m | **violation** |
| R12 | maintenance on | P4, P1u, P2, P3a, ClockBudget | hold |
| R13 | maintenance on | P1w | **violation** |
| R14 | incident re-check off | P2 | **violation** |
| **NC1** | timelock removed, override off | P3a | **must be violated** |
| **NC2** | freeze unbounded | P4 | **must be violated** |
| R15 | `SettleDelay = 0` | X1 | holds |

**Negative controls.** NC1 and NC2 test that P3 and P4 can fail at all. If either control does **not** produce a violation, the property is vacuous in this model and its "holds" result is withdrawn.

## Classification

- **Holds:** TLC explores every reachable state within the horizon and reports no violation.
- **Violation as predicted:** reported with the TLC trace, rendered as a plain-language timeline, and turned into a handoff question naming the assumption it rests on.
- **Unpredicted violation:** reported first, with the trace, before anything else; the model is not changed to make it go away.
- **Unpredicted hold:** reported; for a run designed to show a dependency, it means the dependency is weaker than predicted.

## Process rules

- TLC `2026.12.03.193208` (`tla2tools.jar` SHA-256 `05d74114…f63e`), JVM `-Xmx2g -XX:+UseParallelGC`, `-workers 2 -deadlock -cleanup -noGenerateSpecTE`. `-deadlock` turns off deadlock reporting: the search stops at the horizon by design. TLC state files are written outside this repository and deleted afterwards.
- One TLC run per row above. Each run's configuration is generated from `prereg.json` by `scripts/run_tlc.py` into `model/cfg/`.
- The model, the properties, the constants and the predictions are not edited after this commit. If a run exceeds 3 GB of state files or 45 minutes, it is re-run with `Horizon − 2` and the change is recorded. A defect in the run script that does not touch the model is fixed and recorded.
- `verify.py` (Python standard library only) re-derives every reported number from committed files: the TLC logs, the traces and the source inventory. It also replays every counterexample trace step by step against an independent Python transcription of the transition rules and re-evaluates the violated property on the trace's last state.
- No transactions are sent. The optional replay of real Clarke proposals through the model is out of scope for this study.
