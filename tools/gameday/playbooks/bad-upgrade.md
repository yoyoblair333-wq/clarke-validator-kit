# Bad upgrade

**Default severity:** SEV1 while the node is down; SEV2 if it runs but misbehaves

The kit installs every release **next to** the previous one and points `/opt/genlayer/current` at it, so a rollback is repointing a link ([OPERATIONS.md section 4](../../../docs/OPERATIONS.md#4-upgrading-the-node-version)). The docs split upgrades into **non-breaking** (database carries over) and **breaking** (new consensus deployment, database must be deleted, re-staking required) ([upgrade guide](https://docs.genlayer.com/validators/upgrade)). Rolling back across a breaking upgrade is not a link change: the old deployment may no longer be the one that counts.

## Severity

| Situation | Severity |
|---|---|
| New release will not start, or crash-loops | SEV1 |
| Starts, but `genlayernode doctor` fails, sync stalls, or LLM backends are off | SEV2 |
| Works, with new warnings | SEV3 |

## Detection signals

- The kit's phone alert **DOWN**; `systemctl status genlayer-node`; `NRestarts` climbing.
- `./bin/genlayernode doctor` reports unknown config fields (docs: reconfigure from the new example).
- `genvm interpreter path is stale` (re-run `setup.py` from the real release folder: TROUBLESHOOTING).
- `GenLayerNodeRestartingOften`, `GenLayerNodeNotSynced` (monitoring-pack).
- `glv_gameday.py launch --gate node --pin <new version>` failing on the pin, checksum, mode or sync checks.

## First 5 minutes

1. Acknowledge. Stop a crash loop so it does not spin: `systemctl stop genlayer-node`.
2. Read the last 100 log lines and the release notes' migration section.
3. Decide **fix forward or roll back** within these five minutes. If the fix is not obvious, roll back.

## Mitigation

**Roll back (non-breaking):**

```bash
systemctl stop genlayer-node
ln -sfn /opt/genlayer/<previous version> /opt/genlayer/current
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

**Fix forward:** typical causes are a config copied from the old release (the docs say not to copy blindly), a missing protocol manifest, GenVM setup run from the symlink instead of the real folder, or the `data/` folder not carried over. Mind that `datadir` is relative, so each release folder has its own data (OPERATIONS.md).

**Breaking upgrade:** follow the docs' breaking steps (back up the keystore first, configure from scratch, delete the old stores, re-stake on the new deployment). Do not use `genlayernode run --upgrade` on v0.6 (docs).

## Rollback

The rollback **is** the mitigation above. Before every upgrade, write the previous version and the exact rollback line into `/root/CHANGELOG`, and keep the previous release folder and its tarball until the new one has run through a full epoch.

## Comms template

```
[SEV1] <moniker>: upgrade to <version> failed at <HH:MM UTC>; node down.
Action: rolled back to <previous> / fixing <cause>. Expected back by <HH:MM UTC>.
```

## Drill

`tt-bad-upgrade` (tabletop), then `tech-node-restart` (glv-chaos) to learn your real restart cost.

## Related

[OPERATIONS.md section 4](../../../docs/OPERATIONS.md#4-upgrading-the-node-version) · [TROUBLESHOOTING.md](../../../docs/TROUBLESHOOTING.md) · [glv-doctor](../../glv-doctor/README.md) · [upgrade guide](https://docs.genlayer.com/validators/upgrade) · [changelog](https://docs.genlayer.com/validators/changelog)
