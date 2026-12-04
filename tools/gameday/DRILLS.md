# Game-day drills

Two kinds of drill, one scoring scale, one after-action template.

| Kind | What happens | Changes anything? | Scored on |
|---|---|---|---|
| **Tabletop** (`tt-*`, 8 scenarios) | A facilitator reads timed injects; the team says what they see and do, using the playbook | No | scenario time to detect and to mitigate against the drill's targets, plus the expected actions the team took |
| **Technical** (`tech-*`, 9 drills) | One [glv-chaos](../chaos/README.md) experiment, run through its own guards, dead-man timer and rollback | Dry run: no. `--live`: yes, one fault, rolled back | glv-chaos's measured time to detect and fault-to-steady-state against the experiment's targets, plus rollback and strike-risk hygiene |

`glv_gameday.py drill list` shows them all; `drill show <id>` prints the facilitator script.

## Running a tabletop (20 to 30 minutes)

```bash
python3 tools/gameday/glv_gameday.py drill show tt-key-compromise     # facilitator reads this first
python3 tools/gameday/glv_gameday.py drill run tt-key-compromise --team "alice, bob"
```

Roles: one **facilitator** (reads injects, keeps time, does not help), one or more **responders** (use the playbook as they would for real), optionally a **scribe**.

At the prompt:

| Key | Meaning |
|---|---|
| Enter | show the next inject |
| `d` | the team has identified the incident (recorded at the T+ on screen) |
| `m` | the team has stated a mitigation that would work |
| `n <text>` | a note for the timeline |
| `q` | end the scenario |

The drill is time-compressed: scenario time is the T+ of the inject on screen when the team marks `d` or `m`. Wall time is recorded too. At the end the tool asks which expected actions the team took or named, then prints the score and writes the record and an after-action draft.

## Running a technical drill

```bash
python3 tools/gameday/glv_gameday.py drill run tech-webdriver-crash            # glv-chaos dry run: changes nothing
python3 tools/gameday/glv_gameday.py drill run tech-webdriver-crash --live     # glv-chaos injects, with all its guards
```

glv-gameday only calls `glv_chaos.py run <experiment> --report <file>` (plus `--i-understand --markdown <file>` with `--live`), shows glv-chaos's own output, and scores its JSON report. It adds no fault and no bypass of its own. A dry run is not scored; it reports **readiness** (which glv-chaos guards would refuse a live run now). Read [glv-chaos's game-day runbook](../chaos/GAMEDAY.md) before your first live run: it gives the safe order of experiments and the panic button.

Use the technical drill as a team exercise: while glv-chaos runs, the responder works the linked playbook as if it were real, and the facilitator checks the drill's "the team practises" list.

## Scoring

Out of 100, the same shape for both kinds:

| Part | Points | Full points when |
|---|---|---|
| Detect | 40 | detected at or before the target; falls linearly to 0 at three times the target; 0 if never |
| Mitigate | 40 | mitigated (tabletop) or back to steady state (technical) at or before the target, same curve |
| Actions (tabletop) | 20 | every expected action taken or named, pro rata |
| Hygiene (technical) | 20 | 10 for a clean glv-chaos rollback, 10 for strike risk `none` or `low` (5 if `unknown`) |

Grades: **Strong** 85+, **Solid** 70+, **Developing** 50+, **Keep practising** below 50. The score is a way to compare a team with itself over time, not with other teams. A low first score is the drill working.

Re-score any record or glv-chaos report: `glv_gameday.py drill score <file>`.

## After-action

Every drill writes `drill-<time>-<id>.json` and `drill-<time>-<id>.aar.md` into the record directory (`/var/lib/glv-gameday` as root, mode 600). The draft is filled from [templates/after-action.md](templates/after-action.md) with the timeline, score and missed actions; add the causes, actions and owners within 48 hours. Rebuild it any time: `glv_gameday.py aar <record.json> -o report.md`.

A drill in the last 14 days is one of the launch go/no-go checks (`golive.drill`).

## A sustainable rhythm

- Before launch: one tabletop with whoever is on call, and every technical drill as a dry run.
- Monthly: one tabletop, rotating through the eight.
- Each epoch, while it is cheap: one live technical drill, never more than glv-chaos's elevated-risk budget allows.
- After every upgrade: `tech-node-restart` (dry run, or live when you can afford it) to re-measure your restart cost.
