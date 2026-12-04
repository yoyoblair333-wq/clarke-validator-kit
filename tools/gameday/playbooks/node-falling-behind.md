# Node falling behind (idleness-strike risk)

**Default severity:** SEV2 (SEV1 once you have a strike in the current epoch)

A node that falls behind the chain tip, or is too slow to commit and reveal in time, misses duties. Missed activation, proposal, commit or reveal duties are recorded as idleness strikes. Current defaults: **three strikes in an epoch ban the validator for that epoch and the next**, and each idleness slash is 1% of stake, 80% of it from self-stake ([slashing docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing)). On Bradbury this repo measured 0.8% of self-stake per strike, and all 441 first bans on four deployments fell on exactly the third strike ([three-strikes](../../../research/three-strikes/README.md), [idleness-bans](../../../research/idleness-bans/README.md)). Slashes are enforced after a delay, so the strike is the early signal.

## Severity

| Situation | Severity |
|---|---|
| 5 to 99 blocks behind, catching up | SEV3 |
| 100+ blocks behind, or not catching up, or failed submissions | SEV2 |
| Any strike recorded this epoch and still at risk | SEV1 |
| Banned | SEV1: stop changing things and read the playbook to the end |

## Detection signals

- `GenLayerNodeBlocksBehind`, `GenLayerNodeBlocksBehindCritical`, `GenLayerNodeFarBehind`, `GenLayerNodeNotSynced`, `GenLayerConsensusSubmitFailing` (monitoring-pack).
- glv-doctor `node.sync`: pass under 5 blocks, warn 5 to 99, fail from 100.
- The kit's phone alert: **STALLED** (no log output for 15 minutes).
- On chain: `SlashedFromIdleness` events for your validator; `genlayer staking validator-info <wallet>` shows a ban.

## First 5 minutes

1. Acknowledge. `sudo glv-doctor` and read sync, CPU load, memory, disk and clock.
2. **Local or network?** Compare your block with the public chain RPC. If everyone is behind, this is a network event: do not restart, post an update and watch.
3. **Precompiling?** After a restart GenVM may be precompiling. That is expected; do not restart again.
4. **Starved?** Load, swap, disk, GenVM permits at 0 (`GenVMPermitsExhausted`): see [resource-exhaustion](resource-exhaustion.md).
5. **RPC?** `401` or WebSocket drops: see [rpc-outage](rpc-outage.md).
6. **Clock?** More than a few seconds off: `timedatectl set-ntp true`.

## Mitigation

1. Fix the cause found above. A single restart is fine for a stalled process; a restart loop is not.
2. If the box is undersized, move to a bigger one using the [failover kit](../../../failover/README.md) or the setup guide's restore steps: stop the old node first, never run two with one operator key.
3. If you have strikes, count them against the epoch. One elevated-risk action per epoch is the same budget glv-chaos keeps.
4. If you are banned: note the ban-until epoch from `validator-info`, fix the root cause, keep the node synced. Restarting does not lift a ban.

## Rollback

Undo the specific change you made (the release link, the config backup, the resize). Keep a line for each in `/root/CHANGELOG`.

## Comms template

```
[SEV2] <moniker>: node <n> blocks behind since <HH:MM UTC>. Cause: <CPU / disk / RPC / unknown>.
Impact: may miss duties this epoch. Strikes so far this epoch: <0/1/2>.
Action: <action>. Next update <HH:MM UTC>.
```

## Drill

`tt-falling-behind-strikes` (tabletop), then `tech-rpc-slow-link` and `tech-cpu-saturation` (glv-chaos).

## Related

[glv-doctor](../../glv-doctor/README.md) · [monitoring-pack RUNBOOK](../../monitoring-pack/RUNBOOK.md) · [glv-chaos strike-risk model](../../chaos/README.md#what-it-measures) · [OPERATIONS.md section 6](../../../docs/OPERATIONS.md#6-incident-playbook)
