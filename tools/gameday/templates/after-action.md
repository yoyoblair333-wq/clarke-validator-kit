# After-action report: {{TITLE}}

{{NOTE}}

Blameless. The aim is a better system, not a better excuse. Fill in the blanks within 48 hours and keep it next to `/root/CHANGELOG`.

| | |
|---|---|
| Drill / incident | `{{DRILL}}` ({{TYPE}}) |
| Date | {{DATE}} |
| Started / finished | {{STARTED}} / {{FINISHED}} |
| People | {{TEAM}} |
| Playbook used | `tools/gameday/playbooks/{{PLAYBOOK}}.md` |
| Severity | {{SEVERITY}} |
| Score | {{SCORE}} |
| Time to detect | {{TTD}} |
| Time to mitigate | {{TTM}} |

## Timeline

| Time (UTC) | Scenario time | Event | Detail |
|---|---|---|---|
{{TIMELINE}}

## What went well

{{WENT_WELL}}

## What to improve

{{IMPROVE}}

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
- Change proposed to `tools/gameday/playbooks/{{PLAYBOOK}}.md`:

## Next drill

Re-run this drill after the actions above are done, and compare the score.
