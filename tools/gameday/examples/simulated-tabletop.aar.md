# After-action report: LLM 429 storm on your first provider

> SIMULATED: produced with a simulated clock and scripted answers.

Blameless. The aim is a better system, not a better excuse. Fill in the blanks within 48 hours and keep it next to `/root/CHANGELOG`.

| | |
|---|---|
| Drill / incident | `tt-llm-429-storm` (tabletop) |
| Date | 2027-01-15 |
| Started / finished | 2027-01-15T08:00:45Z / 2027-01-15T08:12:00Z |
| People | primary on-call, backup |
| Playbook used | `tools/gameday/playbooks/llm-provider-outage.md` |
| Severity | SEV2 |
| Score | 96.0 / 100 (Strong) |
| Time to detect | T+3 min (scenario time) |
| Time to mitigate | T+6 min (scenario time) |

## Timeline

| Time (UTC) | Scenario time | Event | Detail |
|---|---|---|---|
| 08:01:30 | T+0 min | start | drill started |
| 08:03:00 | T+0 min | inject | inject 1 shown |
| 08:04:30 | T+3 min | inject | inject 2 shown |
| 08:06:00 | T+3 min | detected | team identified the incident |
| 08:07:30 | T+3 min | note | checked try-order: image-json has no second host |
| 08:09:00 | T+6 min | inject | inject 3 shown |
| 08:10:30 | T+6 min | mitigated | team stated a working mitigation |

## What went well

- Read the actual try-order with glv-llm-chain
- Identified which request types had no second host
- Chose a reload (YAML) vs full restart (new key) correctly
- Planned a second provider on a different gateway

## What to improve

- Posted a SEV2 update using the comms template

## Why it happened (for a real incident)

- Trigger:
- Why it was not caught earlier:
- Why it took as long as it did to fix:

## Actions

| Action | Owner | Due | Done |
|---|---|---|---|
| | | | |

## Did the playbook help?

- Steps that were missing or wrong:
- Steps nobody needed:
- Change proposed to `tools/gameday/playbooks/llm-provider-outage.md`:

## Next drill

Re-run this drill after the actions above are done, and compare the score.
