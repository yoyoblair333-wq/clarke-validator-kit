# Part 3 replicated from the text: the voided-appeal race and the three hotfix invariant breaks, in an independent TLA+ model

**Headline.** I built a new TLA+ model of the transaction lifecycle using only the text of GenLayer Labs' Part 3 paper, *Layered Formal Verification of the Optimistic Democracy Protocol* (genlayerlabs/research @ `9ffae92`). All four of its findings reappear as short counterexamples: **4 of 4 reproduced**.

- The handler race of Finding 5.1 is reachable.
- Restoring a hanging appeal round to the pre-appeal status (the hotfix) breaks commit–reveal integrity (CR2), leader-reveals-first (S3) and quorum–outcome consistency (S5). The shortest traces are 8, 8 and 11 states.
- Without the hotfix, all three hold.
- The paper's repair (exemptions keyed on the restored-after-appeal flag) removes every violation, and the rest of its property catalogue holds.
- Property S6 is marked "pending" in the paper. This is the first outside check of its current form ("successor rounds reset ballots; identity reuse permitted"). **It holds in every checked scope**, and identity reuse is actually reachable, so the check is not vacuous.

Every verdict was independently verified by a second model checker, written separately in Python with no shared code. On every configuration it agrees with TLC on the verdict, the exact number of distinct states, the search depth and the counterexample length.

All checks are bounded (5 validators, up to 3 rounds). They test whether the paper's *described* mechanism produces its *described* results. They do not test the private contracts. See "Strongest counter-argument" below.

## Results, claim by claim

Graded scope **A2**: 5 validators, committee 3, appeal jury 2, rounds 0–2, round-0 draw fixed by symmetry, no tribunal. Scope **C** (4 validators, committee 2, jury 2, tribunal on) adds liveness. Scope **A** (A2 with the tribunal on, TLC only) is listed at the end.

| Paper claim | Verdict | Evidence (scope A2 unless noted) |
|---|---|---|
| **Finding 5.1** – inline vs idleness-sweep race on a hanging `AppealCommitting` round | **Reproduced** | 81 reachable hanging states: 21 appealed from Accepted, 12 from ValidatorsTimeout, 48 from Revealing. In **all 81**, both handlers are enabled and the outcomes differ as the paper says. The sweep restores the pre-appeal status, keeps the decision and slashes exactly the jurors who did not commit. The inline path gives Undetermined and slashes nobody. Once either handler fires, the other is disabled. TLC agrees: `RaceBothEnabled` holds and `HangOutcomes` holds over 6,404,619 states, and both outcome witnesses are reachable in 8 states. |
| **Finding 5.2** – CR2 falsified by the hotfix | **Reproduced** | Before the hotfix, CR2 holds (6,293,611 states). After it, the shortest counterexample is 8 states and ends `SweepHang` → `Revealing` over the voided appeal round with **zero** commits and no leader. A **partial**-commit counterexample (1 of 2 jurors committed) appears at 9 states. |
| **Finding 5.3** – S3 (leader-reveals-first) falsified by the hotfix | **Reproduced** | Before the hotfix, S3 holds. After it, the shortest counterexample is 8 states: `Revealing` with no leader reveal in the current (appeal) round. |
| **Finding 5.4** – S5 (quorum–outcome consistency) falsified by the hotfix | **Reproduced** | Before the hotfix, S5 holds. After it, the shortest counterexample is 11 states: `Accepted`, result MajorityAgree, current round = voided appeal round, agree count 0 against a quorum of 2. The partial-commit variant appears at 12 states. |
| **§5.4 repair** – exemptions keyed on the restored flag | **Reproduced** | With both handlers live: TypeOK, CR1, CR2x, CR3, S1, S2, S3x, S4, S5x, S6, tribunal isolation, the race properties and no deadlock. No violation in 6,404,619 states, depth 30. |
| **S6** (Appendix A, "Pending") – successor rounds reset ballots; identity reuse permitted | **Newly checked: holds in scope** | Holds before the hotfix (6,293,611 states), with the hotfix (6,308,043) and repaired (6,404,619). The identity-reuse witness is reachable in 5 states (a successor committee re-seats round-0 validators). The older fresh-identity formulation is falsified by that same trace, which is what the paper's change of wording expects. |
| L1 / L2 – termination; open appeals and tribunals close | **Hold** (TLC, scope C; graph proof, A2 and C) | TLC under weak fairness: 233,812 / 245,236 / 250,885 states (pre-hotfix / hotfix / race). Python on every scope found no cycle, no non-terminal deadlock and no terminal state with an open tribunal. |
| L3 – queues drain | **Not checked** | No transaction queue in this model. |

**Agreement score: 4/4 findings; repair reproduced; S6 holds in scope.**

### Scope A: tribunal on, TLC only, not cross-checked

Scope A has the same sizes as A2, plus deterministic-violation reveals and the parallel tribunal.

- **Findings 5.1–5.4: 4/4 reproduced.**
  - Pre-hotfix catalogue (CR2, S3, S5 and the rest, with tribunal isolation): holds over **37,533,842** states, depth 31.
  - Race properties: hold over **38,084,569** states, depth 31.
  - Hotfix counterexamples have the same shapes and lengths as in A2. CR2 and S3 break at 8 states, S5 at 11, and the partial-commit variants at 9 and 12.
- **Repaired catalogue: not established in scope A.** That run was stopped twice by the machine's shared memory limit, before any result (deviation D6). The repair result therefore rests on scopes A2 and C.

### Distinct states and depth (TLC = Python on every row)

| Scope / system | Distinct states | Depth |
|---|---|---|
| A2 pre-hotfix (inline handler, no appeal from Revealing) | 6,293,611 | 30 |
| A2 hotfix (sweep handler, appeal from Revealing) | 6,308,043 | 30 |
| A2 race / repaired (both handlers) | 6,404,619 | 30 |
| A2 current, inline only (exploratory) | 6,404,433 | 30 |
| C pre-hotfix / hotfix / race / current-inline | 233,812 / 245,236 / 250,885 / 250,828 | 25 |

These counts are not comparable with the paper's 161,108 and 2,849,563 states. Those come from the authors' own specifications, whose variables and bounds differ.

## A question the text leaves open (reported neutrally)

The paper attributes the CR2 and S3 breaks to the hotfix. In this model they also appear **without** the hotfix in one configuration: appeals from Revealing are allowed (the paper says this is "in the current revision"), and an *unsuccessful* appeal restores `previousStatus`. Under those two assumptions, a failed appeal lodged from `Revealing` returns the transaction to `Revealing` over the appeal round. That round has no leader, so CR2 and S3 fail with a 13-state trace (configuration CurrentInline; exploratory, not graded). S5 still holds there, because a failed appeal has an agree majority.

The text does not say what the appeal-failure path restores when the pre-appeal status was `Revealing` (choice M13 in `prereg.json`). The paper notes that its restored-after-appeal flag was already set by that path, and the §5.4 exemptions cover such states either way. So this does not contradict the paper. It is a point the text could state explicitly.

## What was built

- `spec/Part3Voided.tla` models one transaction, written from §2.1–2.3, §4.3, §5 and Appendix A only:
  - the 14 stored statuses;
  - round-0 and successor committees (identity reuse allowed) and appeal juries drawn from unconsumed validators;
  - commit–reveal with the leader's commit and reveal;
  - leader and validator appeals with `previousStatus`;
  - the appeal-failure restore, which sets the restored-after-appeal flag;
  - the hanging-appeal condition with **both handlers as nondeterministic alternatives** (§5.2: "the nondeterminism is the race");
  - the revert that leaves the current round on the voided appeal round;
  - a deterministic-violation tribunal running in parallel;
  - finalization and cancellation.

  Every choice the text leaves open is numbered M1–M13 in `prereg.json` and cited in the module.
- `spec/cfg/*.cfg` holds the TLC configurations, written by `spec/make_cfgs.py`; `plan.json` maps each run to its expectation.
- `xcheck/bfs_model.py` is the independent explicit-state BFS checker. It has its own state encoding, transition code and property code, and computes state counts, depth, shortest counterexamples, action properties, a cycle and deadlock graph proof of L1 and L2, and a per-state inspection of every hanging state.
- `reproduce.py` reruns everything and grades the pre-registered claims into `results/results.json`. It keeps TLC logs, with counterexample traces, in `results/tlc/`, Python results with traces in `results/xcheck/`, and timestamps in `run_log.txt`.

### Rerun

```
python3 reproduce.py --scopes A2,C                 # graded scope + liveness, about 1 h on 2 CPUs
python3 reproduce.py --scopes A --skip-xcheck      # optional, TLC only, several hours
python3 manifest.py && sha256sum -c MANIFEST.sha256
```

This needs Java 11+ and `tla2tools.jar` (pass `--jar`, or set `TLA2TOOLS`), plus Python 3.9+ with no packages. The run used TLC 2026.12.03 (jar sha256 `05d74114…99bb32f63e`), OpenJDK 21 and Python 3.13.

## Pre-registration and deviations

- `prereg.json` is sha256 `687f72c4…690d9a` (see `prereg.sha256`). It was committed alone in `be08443` before any model existed. It lists the claims, the 13 open modelling choices, the properties, the configurations, the bounds and the pass/fail rules.
- The module, configurations and Python checker were committed in `eda1d43` before the first model-checking run.
- `deviations.json` records every later change and why:
  - **D1**, made before any run: an appeal needs room for its successor round.
  - **D2**: a symmetry reduction fixing the round-0 draw. All validators are interchangeable at that point and every property is symmetric, so verdicts are preserved.
  - **D3**: TLC checks liveness on scope C, and a graph proof covers it everywhere.
  - **D4**: graded scope A2 is scope A without the tribunal. The pre-registered scope A reached more than 25M states, past the 7 GB cross-check limit. Scope B (6 validators) was not run.
  - **D5**: two added witness properties requiring a *partial* commit set.
  - **D6**: scope A runs only the violation configurations plus three hold runs. The repaired run was stopped twice by the memory limit.

  D6 limits scope A to the runs the graded claims need. D2–D4 and D6 were made for resource reasons only. None changes a transition of the model as pre-registered.

## Limitations

- **Bounded.** There are 5 validators and at most 3 rounds (one appeal). Results certify these instances only, as the paper itself says of its own runs (§6.2).
- **Not modelled:**
  - leader rotation, idle-validator replacement and the minus-two size adjustment (S4 is checked against a fixed two-size schedule, so it is close to true by construction);
  - fees, bonds and rewards (Finding 5.4's economic exposure is described, not computed);
  - the queue (L3), the stuck-after-appeal guard and administrative recovery. The paper lists the last two as unmodelled too (§6.3).
- **Simplified decisions.** There are three outcomes (Accepted / ValidatorsTimeout / Undetermined), with non-revealers counted as timeouts. Reveals against a voided round are *rejected* (M5); the paper says this is undecided in the implementation. With "accepted" instead, the S3 break would show a different trace.
- **Hanging is nondeterministic** in time: any uncommitted juror makes the round hang. No clock is modelled.
- **S2 and S6 are partly true by construction.** The model keeps per-round ballots and never copies them, so the S6 check mainly confirms that no path discussed in the paper (sweep revert, failure restore, leader appeal, successful appeal) carries ballots across rounds. It does not confirm what the contracts do.
- **The two checkers share the modelling choices**, by design, since both implement the same pre-registered reading. Their agreement rules out coding errors in either one. It does not rule out a wrong reading of the paper.

## Strongest counter-argument

The paper states the cause of the three breaks in one sentence: "the revert restores the pre-appeal status while the transaction's current round remains the voided appeal round". A model built from that sentence will reproduce them almost by construction. So this replication mainly shows two things:

- the paper's account is **internally sufficient**: the described mechanism alone produces exactly the three described breaks and no others in this catalogue, and the described repair removes exactly those;
- the paper's catalogue is **consistent** with a protocol that has the described race.

It is not an independent look at the Solidity code, which is private. A genuinely independent check would need the pinned contracts at `40c4f458` and the authors' specification repository, which are not public.

The S6 result likewise checks the *stated* property against a *described* successor construction. It does not check whether the implementation resets ballots.

## Files

- `README.md` is this report.
- `prereg.json` and `prereg.sha256` are the pre-registration and its hash.
- `deviations.json` lists D1–D6.
- `spec/Part3Voided.tla`, `spec/make_cfgs.py` and `spec/cfg/` are the model and its configurations.
- `xcheck/bfs_model.py` is the independent checker.
- `reproduce.py` reruns and grades; `manifest.py` writes `MANIFEST.sha256`.
- `results/results.json`, `results/tlc/*.log`, `results/xcheck/*.json` and `run_log.txt` are the outputs (home-directory paths in logs are written as `~`).

Source: genlayerlabs/research @ `9ffae92cf4d102a8527a074eafbbd830af2ea721`. Paper PDF sha256 `231f9096…6014c3c`. Related: Part 4 §F.4 ("the voided appeal path remains economically undefined").
