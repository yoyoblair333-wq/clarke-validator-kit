# Validator failover for GenLayer Clarke

This is an active/standby failover setup for a GenLayer Clarke validator. A second server stays synced and ready, with its node **stopped**. If the primary goes down, the standby **fences** the primary (proves it can no longer run) and then takes over. It never runs two nodes with the same operator key.

## Why fencing first

A validator's operator key must sign from **one place at a time**. Failover that simply "starts the backup when the primary looks down" breaks that rule whenever the primary is actually still alive, for example during a network split, a hung SSH connection or a slow disk. Both nodes then sign, which risks equivocation and slashing. So this kit only promotes the standby after one of these is **confirmed**:

1. **Soft fence:** over SSH, the primary's `genlayer-node` is stopped **and masked**, so a reboot or watchdog can't bring it back.
2. **Hard fence:** if the primary can't be reached, the **Hetzner Cloud API** powers the primary server off and the script waits until the server reports `off`.

If neither can be confirmed, failover is **blocked** and you get an urgent alert. A short outage is better than double signing.

## How it works

```
cron (every minute on STANDBY) → clarke-failover-watch
  primary healthy?  (node active AND logged something in the last 10 min)
    yes → reset failure counter
    no  → counter+1; below FAIL_THRESHOLD (default 5) → wait
          at threshold → fence primary (SSH stop+mask, else Hetzner power-off)
                         fenced?  no  → BLOCK + urgent alert, standby stays stopped
                                  yes → start genlayer-node-standby → role=active + alert
```

Recovery is a deliberate, manual step: `clarke-failback` stops and masks the standby, **confirms it's down**, then unmasks and starts the primary.

## Files

| File | Purpose |
|---|---|
| `setup-standby.sh` | Turns a server built with this kit's `install.sh` into a warm standby. It masks the normal unit, creates `genlayer-node-standby.service` (not enabled), makes a dedicated SSH key, and installs the cron watcher. |
| `failover-watch.sh` | The health check, fencing and promotion logic (runs every minute). |
| `failback.sh` | Safe manual hand-back to the repaired primary. |
| `failover.env.example` | Settings: threshold, stall window, optional Hetzner token, ntfy topic. |
| `tests/run-tests.sh` | Simulation tests with mocked `ssh`, `systemctl` and `curl`. |

## Setup (standby on its own server)

1. On a new Ubuntu server, run the kit's `install.sh` with the **primary's** validator and operator addresses. Add the keys with `setkey.sh`, `setllm.sh` and `setnodepass.sh`. Copy the primary's operator keystore over (it stays encrypted) and run `import-operator.sh`.
2. Run `sudo bash failover/setup-standby.sh root@<PRIMARY_IP>`.
3. Add the printed public key to the primary's `/root/.ssh/authorized_keys`.
4. Optional: put a Hetzner API token and the primary's server ID in `/etc/clarke-failover.env` so it can hard-fence.
5. Watch the events log: `tail -f /var/lib/clarke-failover/events.log`.

**Do not run the standby on a server that already runs a different validator** with the default paths and ports. The two nodes would clash on `/opt/genlayer`, ports 9151/9153/9155, 3999 and 4444. Use a dedicated standby box, or change all of those first.

## Tests

```
$ bash failover/tests/run-tests.sh
1. healthy primary                          → no promotion after 20 healthy checks; standby never started
2. primary down, below threshold            → no promotion after 4 failures; primary not fenced yet
3. threshold reached, SSH fence works       → promoted on the 5th failure; fence happened BEFORE standby start
4. primary unreachable, no API token        → NOT promoted (split-brain avoided); blocked event logged
5. primary unreachable, Hetzner hard fence  → promoted only after confirmed power-off
6. flapping primary                         → counter resets; never promotes without 5 failures in a row
7. standby fails to start                   → role stays standby; failure logged + alert
8. failback                                 → standby stopped BEFORE primary started; roles restored
17 passed, 0 failed
```

## Notes and limits

- **Downtime is reduced, not zero.** The default takeover time is about 5–6 minutes (5 checks plus fencing plus node start), because waiting a few minutes is what prevents false failovers. Lower `FAIL_THRESHOLD` to take over sooner.
- The standby keeps the software, config and keys ready, but its node is stopped, so it syncs when it starts. Keep it on the same node version as the primary.
- These scripts are covered by the simulation tests above. Run a planned drill (stop the primary, watch the standby take over, then fail back) before relying on them in production.
