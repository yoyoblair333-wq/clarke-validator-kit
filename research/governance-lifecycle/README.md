# Governance before the handoff: a model-checked state machine of a Clarke proposal's lifecycle, veto, Risk Review, council actions and freeze clock

**Clarke's governance stack is deployed with production windows and is still owned by the deployer. The handoff to governance is "not before epoch 5" (`genlayer-networks@f1f0c92`, `clarke/README.md:72`). I wrote the lifecycle of one proposal as a TLA+ model: its 14 states, the four Security Council actions that act on it, the GLF veto, override and Risk Review, and the governance clock's freezes, freeze budget and maintenance. Every action is tied to an ABI function and every guard to a named revert error. I then had TLC check five properties a voter would take for granted. In a reduced scope they all hold, exhaustively over 31,131,146 states, but only under assumptions that neither the ABI nor the POC README states. Removing each assumption gives a short counterexample. Those traces are the result: 9 handoff questions, each with a timeline.**

Plain-English version: if someone settles every passed proposal promptly, late votes extend the deadline at most once, maintenance is short and every window is shorter than the freeze-budget period, then every proposal ends within a fixed time, council actions only land where they should, nothing executes without a timelock, and a freeze cannot stretch a window by more than its budget. Each of those "ifs" is something only the contract source can confirm, and the source is private. Two exits from "final" states are designed in and should be documented as such: a veto can be overridden, and a failed execution can be retried. In the model, an override has no deadline at all.

Both negative controls behave as required. Removing the timelock produces an execution with no timelock (NC1), and an unbounded freeze stretches a window past the budget (NC2). Every counterexample replays step by step through an independent Python transcription of the rules, and on three small scopes that transcription counts exactly the same number of states as TLC. `verify.py` re-derives every number here using the standard library only.

---

## How the study was run

1. **Pre-registration first.** Commit `fd329a1` (originally `ec5fdad`, renumbered by the repository's author-metadata rewrite; see `COMMIT-ID-MAP.md`) froze the model, the action-to-ABI map, the guard-to-error map, assumptions A-1 to A-14, properties P1–P5, an exploratory X1 and 17 runs with predicted outcomes. All of that was committed before TLC had run once. `PREREGISTRATION.sha256` still matches.
2. **Sources.** `genlayer-consensus-governance@7267ca9` (the official POC UI, whose comments describe contract behaviour) and `genlayer-networks@f1f0c92` `clarke/abi/governance/`: 13 artifacts with 304 functions, 283 errors and 112 events (`data/abi_inventory.json`). The contract source is private. Every guard in the model is labelled [ABI], [POC], [RM] or [A-n], and where the sources are silent the model allows **both** behaviours.
3. **TLC** 2026.12.03 with `-Xmx2g -XX:+UseParallelGC -workers 2`. State files were kept outside the repository and deleted afterwards.
4. **Deviations** (`PREREG_AMENDMENTS.md`). The base scope did not fit the pre-registered 3 GB limit for state files: R03 passed 60 million states before it was stopped. The "holds" runs were therefore repeated in a reduced scope S with a search restriction that is sound for the properties concerned. One pre-registered property (P4) had a terminal-state artefact, so a restricted version P4w was added; the frozen model is unchanged (`model/PostHoc.tla` extends it). One run (R09) was designed so that it could not fail and was repeated as X09.

## Results

| property | result | where |
|---|---|---|
| **P1** every proposal reaches a terminal state within a bounded number of clock steps, freezes included | **holds** in scope S (X01, 31,131,146 states) under a settle keeper and at most one late-quorum extension. **Fails** without a keeper (R08), with more extensions (X09) and with maintenance (R13). Two of the seven terminal states can be left: Vetoed by an override (R02) and Execution Failed by a retry (XR). No other exit exists (X03). | RESULTS.md |
| **P2** no council action applies outside the state it requires (`governance.ts:38–41`) | **holds** (X01) if `executeAction` re-checks a Risk Review action's incident. **Fails** without that re-check: an approval created in Timelock executes after the proposal was voided (R14) | |
| **P3** an executed proposal passed through Timelock and was never Vetoed | timelock part **holds** (X01), and the whole of P3 holds without override (X06, 1,483,166 states). **Fails** with override: a vetoed proposal executes (R04). Negative control NC1: **violated, as required** | |
| **P4** a freeze cannot extend any window beyond the freeze budget | **holds** for windows with a deadline (P4w, X01) when every window is shorter than the budget period and there is no maintenance. **Fails** for a window longer than the period (X10), with maintenance (X11, R11) and, not predicted, with maintenance plus freezes (X12). Negative control NC2: **violated, as required**. P4 as written also failed in a terminal state (R01), which is an artefact | |
| **P5** Succeeded is transient | **holds** under a settle keeper (X01). **Fails** without one (R07). The "can still fail at settle" sentence the backlog cites is about elections, not proposals | |

Pre-registered predictions: 12 of the 17 pre-registered runs completed, and 11 came out as predicted. R01 was the exception, stopped by P4's terminal-state artefact (R10's predicted violation came from the same artefact; its companion X10 shows the real one). The five that did not complete were repeated in scope S: R03, R06, R12 and R15 as X03, X06, X12 and X15, and R09 as X09. Post hoc there were two more unpredicted results, X12 and X15, described in RESULTS.md.

## The 9 handoff questions

Each question names the assumption it rests on and the run whose trace shows why it matters. The traces are written out as plain-language timelines in [`data/timelines.md`](data/timelines.md). Model time is in ticks, where one tick stands for one unit of the shortest window.

| # | question for the handoff review | why it matters (trace) | rests on |
|---|---|---|---|
| Q1 | Is `overrideVeto` limited in time, and which state does an overridden proposal enter: a fresh Veto Window, Risk Review or Timelock? | The ABI has no error such as an override-window-closed. In the model a Vetoed proposal is revived and executes (R04). If an override goes straight on, the GLF gets no new window (X15) | A-8; ABI `overrideVeto`, `overrideCount` [ABI] |
| Q2 | After a caught execution failure with `retryAllowed`, does the proposal stay Queued or enter Execution Failed, and can Execution Failed be retried after the execution deadline? | The POC says both. Execution Failed is left by a retry (XR) | A-9; POC `TransactionButton.tsx:19–28` vs `ProposalPage.tsx:225` [POC] |
| Q3 | Who settles a Succeeded proposal, and by when? Is there a keeper? | Nobody settles, so Succeeded persists (R07) and the proposal never reaches a terminal state (R08) | A-3; POC `proposalNextAction(3)` [POC] |
| Q4 | Is the veto window anchored at vote end or at settle? | The POC computes `vetoClose = voteEnd + window`. A settle one tick late sends a passed proposal straight to the timelock, and the GLF never had an open window (R05) | A-12 [POC] |
| Q5 | Is the number of late-quorum extensions capped? | Each extension adds time, and four of them push the end of life past the bound computed for one (X09) | A-4; ABI `lateQuorumWindow`, `VoteEndExtended` [ABI] |
| Q6 | How long is the rolling period of `WINDOW_BUDGET`, and is every proposal window (preparation, voting, veto, review, timelock, execution) shorter than it? | A window longer than the period can be frozen once per period, so the budget does not bound its stretch (X10) | A-6; POC "rolling allowance" hint [POC]; the period has no getter [ABI] |
| Q7 | Is maintenance (`beginMaintenance`) bounded in time, or counted against the freeze budget? | Maintenance stops governance time with no cap in the ABI; a window stalls for as long as it lasts (X11, R13) | A-7; POC maintenance note [POC] |
| Q8 | Is the freeze budget's period measured in wall time or in governance time? | With wall-time accounting, maintenance can hold a window open across a budget period, so a second freeze fits inside the same window (X12, not predicted) | A-6, A-7 |
| Q9 | Does `executeAction` re-check a Risk Review action against the proposal's current state (`IncidentMismatch`), or only `createAction` (`NoActiveIncident`)? | Without a re-check, an approval created in Timelock executes after the proposal was mechanically voided (R14) | A-5; POC `governance.ts:30–37` [POC]; ABI errors [ABI] |

**Assumption checks without a trace** (the model allows both readings, so no property depends on them, but each one shaped the model):

- A-2: which GovernanceVoting functions revert `Frozen()`?
- A-10: what triggers a mechanical void (`ProposalVoided(id, true)`), and in which states?
- A-11: can `raiseClass` add Risk Review to a proposal?
- A-13: the exact ETA rules when the GLF and the council each approve Risk Review.
- A-6: is a freeze's effective length min(cap, budget left)?

## How GenLayer could use it

- **As a checklist for the handoff review.** Q1–Q9 can each be answered from the contract source in a sentence. An answer either confirms an assumption, and the matching property then holds in the model, or changes a guard in `model/GovLifecycle.tla`, after which the runs can be repeated with `scripts/run_tlc.py`.
- **As a regression model.** The module has 25 actions, each tagged with its ABI function and revert error. When the source is published, each [A-n] tag can be replaced by a line reference.
- **Optional replay.** Feeding every real Clarke proposal's `ProposalStateChanged` sequence through the model as a trace check would test the model against the chain. It needs read access to Clarke's RPC and was out of scope here (0 transactions were sent).

## Reproduce

```bash
git clone https://github.com/genlayerlabs/genlayer-consensus-governance gov && git -C gov checkout 7267ca9
git clone https://github.com/genlayerlabs/genlayer-networks net && git -C net checkout f1f0c92
python3 scripts/abi_inventory.py net gov                     # data/abi_inventory.json, data/sources.json
python3 scripts/run_tlc.py tla2tools.jar /tmp/states R02     # one pre-registered run
python3 scripts/run_tlc.py tla2tools.jar /tmp/states --plan posthoc.json X01   # about 9 minutes, about 2 GB of state files
python3 scripts/summarise.py && python3 scripts/timeline.py
python3 verify.py [net gov]                                  # standard library only; --quick skips the state-count cross-check
```

## Files

| path | what |
|---|---|
| `PREREGISTRATION.md`, `prereg.json`, `PREREGISTRATION.sha256` | frozen before the first TLC run |
| `PREREG_AMENDMENTS.md`, `posthoc.json` | deviations D1–D5 and the post-hoc runs |
| `model/GovLifecycle.tla` | the model (frozen) |
| `model/PostHoc.tla` | post-hoc additions: `NotDead`, `P4w`, `P4mw`, `NegOne` (extends the model, changes nothing in it) |
| `model/cfg/*.cfg` | one TLC configuration per run, generated from the plans |
| `scripts/abi_inventory.py` | ABI inventory and pinned source excerpts |
| `scripts/run_tlc.py`, `scripts/summarise.py`, `scripts/timeline.py`, `scripts/scrub_log.py` | run TLC, summarise logs, render traces, strip machine-specific paths from logs |
| `scripts/twin.py` | independent Python transcription of the transition rules (trace replay, state counts) |
| `data/tlc/*.log`, `data/tlc/*.trace.json`, `data/tlc/stopped_runs.json` | TLC output, counterexamples, runs stopped at a limit |
| `data/results.json`, `data/timelines.md` | summary of all runs; traces as timelines |
| `data/abi_inventory.json`, `data/sources.json` | the 13 ABI artifacts' items and hashes; cited source lines with file hashes |
| `verify.py` | stdlib re-derivation of every number |
| `RESULTS.md` | run-by-run results |
| `MANIFEST.sha256` | SHA-256 of every file in this folder |

## Limitations

- **No contract oracle.** The model rests on the ABI, the POC and the README. Every inference is labelled, and none is a claim about the private contract code. The POC may simplify the deployed rules.
- **Scaled-down time and a reduced scope.** Windows are 1–2 ticks. The exhaustive "holds" results are for scope S (D2), not the pre-registered base scope, which did not fit the disk limit. The properties compare orders and sums, so they do not depend on real magnitudes, but a bug that needs, for example, three overrides or two open council actions is outside the scope (MaxOverride 1, one open action).
- **Maintenance runs were not exhaustive.** X12b (P1u, P2, P3a and ClockBudget with maintenance on) was stopped at the limits after 26,220,039 states, with no violation found up to that point.
- **One proposal in isolation.** Interactions between proposals (live-proposal caps, a Veto Override proposal's own lifecycle, which is abstracted into one step) and the emergency path (`emergencyExecute`) are not modelled.
- **ClockBudget under the search restriction** covers clock histories only while the proposal is alive (D2).
