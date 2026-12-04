# Stuck appeal

**Default severity:** SEV3 (SEV2 if your node is on the appeal committee and failing to commit or reveal)

An appeal challenges a decided transaction before finalization. A validator appeal sends the decision to a fresh committee of N + 2 validators that commit and reveal votes (`AppealCommitting`, `AppealRevealing`); the appeal window pauses while it votes ([appeals docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process)). From an operator's seat, an appeal is "stuck" when it stays in a voting phase far longer than usual, or when your node is selected and cannot finish its part. Failure to reveal a committed vote is a slash and a strike (slashing docs), so your node's part matters even when the transaction is not yours.

## Severity

| Situation | Severity |
|---|---|
| A transaction you care about sits in an appeal phase much longer than usual; your node is not involved | SEV3 |
| Your node is on the committee and its commit or reveal is failing | SEV2 |
| Your node committed and may miss the reveal | SEV1 (a missed reveal is slashed) |

## Detection signals

- A transaction status that stays in `AppealCommitting` or `AppealRevealing`. In this repo's Bradbury measurements a failed validator appeal took a median of 15 seconds of voting and at most 186 ([appeal-window study](../../../research/appeal-window/README.md)); minutes is unusual.
- `GenLayerConsensusSubmitFailing` (monitoring-pack) while your node holds an appeal seat.
- Your node log shows the transaction but no successful submission.

## First 5 minutes

1. Acknowledge. Is **your node** on the committee? Look for the transaction in your node log.
2. If yes: is the node synced, are LLM backends answering (the appeal re-runs the contract's non-deterministic work), is the webdriver healthy? `sudo glv-doctor`.
3. **Do not restart the node while it has committed and not yet revealed** unless it is already unable to submit. A restart can turn a late reveal into a missed one.
4. If no: there is little to do locally. Record the hash and times.

## Mitigation

1. Fix whatever is blocking your node's submission using the matching playbook ([llm-provider-outage](llm-provider-outage.md), [rpc-outage](rpc-outage.md), [node-falling-behind](node-falling-behind.md)).
2. Report a transaction that stays stuck to the GenLayer team with the hash, the phase and the times you observed. Do not appeal again yourself just to "unstick" it: an appeal costs an exact charge and starts its own process.

## Rollback

Nothing to roll back unless you changed configuration under the other playbooks.

## Comms template

```
[SEV3] <moniker>: transaction <hash prefix> in <AppealRevealing> for <n> min (since <HH:MM UTC>).
Our node <is / is not> on the committee; our submissions <succeeded / failing: cause>.
Reported to the GenLayer team at <HH:MM UTC>. Next update <HH:MM UTC>.
```

## Drill

`tt-stuck-appeal` (tabletop).

## Related

[appeal-window study](../../../research/appeal-window/README.md) · [appeals docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process) · [finality docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/finality) · [slashing docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing)
