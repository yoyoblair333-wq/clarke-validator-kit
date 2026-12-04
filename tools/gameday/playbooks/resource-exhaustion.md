# Disk or memory exhaustion

**Default severity:** SEV2 (SEV1 when the node or its database is about to stop)

A full disk stops writes to the node's database and logs; memory pressure makes the kernel kill processes, and headless Chrome in the webdriver is usually the first one (OPERATIONS.md). GenVM also meters memory in permits: a non-deterministic execution costs 8 permits and every 8 GiB of free memory admits one at a time ([system requirements](https://docs.genlayer.com/validators/system-requirements)).

## Severity

| Situation | Severity |
|---|---|
| Disk under 20% free, or swap in steady use | SEV3 |
| Disk under 10% free, `HostDiskWillFillIn24h`, OOM kills of the webdriver, permits at 0 | SEV2 |
| Disk full, or the node process killed | SEV1 |

## Detection signals

- `HostDiskSpaceLow`, `HostDiskSpaceCritical`, `HostDiskWillFillIn24h`, `HostMemoryLow`, `HostSwapHeavy`, `GenVMPermitsExhausted` (monitoring-pack).
- glv-doctor `host.disk` (warn under 20%, fail under 10%), `host.ram`, `host.swap`.
- `dmesg | grep -i 'killed process'`; `docker inspect -f '{{.State.OOMKilled}}' genlayer-node-webdriver`.

## First 5 minutes

1. Acknowledge. `df -h /opt/genlayer`, `free -h`, `swapon --show`.
2. Find the growth: `du -sh /opt/genlayer/*/data /opt/genlayer/*/logs`, `docker system df`, `journalctl --disk-usage`.
3. Free space **safely** (Mitigation 1). Never delete the node's `data/` folder or keystore to make room.

## Mitigation

1. **Disk, quick:** remove dangling Docker images (`docker image prune -f`, also offered by glv-autopilot), vacuum the journal (`journalctl --vacuum-size=500M`), remove release tarballs and old release folders you will not roll back to.
2. **Disk, lasting:** grow the volume with your provider; keep 20% free. Logs rotate on their own (`maxsize 10`, `maxage 7`).
3. **Memory:** restart the webdriver if it is the one holding memory; add swap (the docs recommend generous swap in addition to 16 GB RAM); set `genvm.permits` explicitly if you add swap (system requirements page).
4. **Undersized host:** move to a bigger one using the failover kit or a planned restore, stopping the old node first.

## Rollback

Deleted images are re-pulled on demand. A deleted old release folder cannot come back, so keep the one you would roll back to. Added swap: `swapoff` and remove the line from `/etc/fstab`.

## Comms template

```
[SEV2] <moniker>: disk <x>% free / memory pressure on the validator host since <HH:MM UTC>.
Impact: none yet / possible missed duties if it fills.
Action: freed <n> GB, volume resize scheduled <time>. Next update <HH:MM UTC>.
```

## Drill

`tt-disk-memory-exhaustion` (tabletop), then `tech-disk-fill-critical` (glv-chaos, fills to 9% free and removes the file, with a dead-man timer).

## Related

[glv-doctor](../../glv-doctor/README.md) · [monitoring-pack RUNBOOK](../../monitoring-pack/RUNBOOK.md) · [OPERATIONS.md section 2](../../../docs/OPERATIONS.md#2-resource-checks-weekly)
