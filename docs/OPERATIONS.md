# Clarke validator operations runbook

Day-2 operations for a GenLayer Clarke validator built with this kit: what to check, how to do routine changes safely, and what to do when something breaks. It assumes the default paths from `install.sh`.

| Path | What it is |
|---|---|
| `/opt/genlayer/<version>/` | The node release (real folder) |
| `/opt/genlayer/current` | Symlink to the running release |
| `/opt/genlayer/current/configs/node/config.yaml` | Node config |
| `/opt/genlayer/node.env` | Secrets (mode 600). **Never `cat` this on a shared screen.** |
| `/root/.genlayer/keystores/` | CLI wallets (owner/operator keystores) |
| `/root/.gl-validator` | Validator wallet address used by the monitor |
| `/root/.ntfy_topic` | ntfy topic for phone alerts |
| `/root/.gl-monitor.state` | Monitor's last known state |

---

## 1. Daily health check (2 minutes)

```bash
systemctl is-active genlayer-node                 # expect: active
systemctl show genlayer-node -p NRestarts         # restarts since boot; should stay flat
journalctl -u genlayer-node --since "-15 min" --no-pager | tail -20
docker ps --filter name=genlayer-node-webdriver --format '{{.Status}}'   # expect: Up … (healthy)
cat /root/.gl-monitor.state
genlayer staking validator-info "$(cat /root/.gl-validator)" --network testnet-clarke
```

Red flags:

- `NRestarts` climbing → the node is crash-looping. Read the last 100 log lines before anything else.
- No log lines in the last 15 minutes → the node has stalled. The monitor will also have alerted.
- Webdriver `unhealthy` → the watchdog should fix it within 5 minutes. If it keeps coming back, see section 6.
- `validator-info` shows banned or quarantined → read the staking state before restarting anything.

## 2. Resource checks (weekly)

```bash
df -h /opt/genlayer          # keep at least 20% free; data and logs grow
free -h; swapon --show       # heavy swap use means the box is undersized
du -sh /opt/genlayer/current/data /opt/genlayer/current/logs
```

Logs rotate on their own (`maxsize 10`, `maxage 7`, compressed). If disk runs low anyway, look at `docker system df` and prune old images, not the node's `data` folder.

## 3. Restarting safely

```bash
systemctl restart genlayer-node && journalctl -u genlayer-node -f
```

The first start after a restart may re-run GenVM precompile (`precompile cache has no completion record; precompiling again`). That's normal and takes a few minutes. Don't restart again while it's precompiling.

## 4. Upgrading the node version

Always install the new release **next to** the old one, so rollback is just repointing a symlink.

```bash
NEW=v0.6.2   # example
cd /opt/genlayer
base=https://storage.googleapis.com/gh-af/genlayer-node/bin/amd64/$NEW
curl -fLO $base/genlayer-node-linux-amd64-$NEW.tar.gz
curl -fLO $base/genlayer-node_${NEW}_SHA256SUMS
sha256sum -c --ignore-missing genlayer-node_${NEW}_SHA256SUMS      # must say OK
mkdir -p $NEW && tar -xzf genlayer-node-linux-amd64-$NEW.tar.gz -C $NEW --strip-components=1
cd /opt/genlayer/$NEW && python3 /opt/genlayer/$NEW/opt/genvm/current/bin/setup.py   # from the REAL folder
mkdir -p configs/node && cp /opt/genlayer/current/configs/node/{config.yaml,protocol-manifest.json} configs/node/
systemctl stop genlayer-node
ln -sfn /opt/genlayer/$NEW /opt/genlayer/current
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

Check the release notes for config changes before you copy the old `config.yaml` across. Also check whether the release needs a newer protocol manifest (`https://docs.genlayer.com/validators/clarke.protocol-manifest.json`).

**Rollback:** `systemctl stop genlayer-node && ln -sfn /opt/genlayer/<old> /opt/genlayer/current && systemctl start genlayer-node`.

**Data folder note:** `datadir` is relative (`./data/node`), so each release folder has its own data. After an upgrade, either copy or move `data/` from the old release before starting, or expect a fresh sync.

## 5. Rotating keys and secrets

| Change | How |
|---|---|
| Conduit RPC key | `bash /root/setkey.sh`, then restart |
| LLM key | `bash /root/setllm.sh`, then restart |
| Node keystore password | `bash /root/setnodepass.sh`, re-import the operator, then restart |
| Operator key (suspected compromise) | Create a new operator account, assign it from the **owner** wallet through the staking contract's operator-transfer flow, import the new keystore on the node, restart. The old operator holds no stake, so the immediate risk is signing, not funds. The wizard in [`tools/glv-rotate`](../tools/glv-rotate/README.md) does this in order, with a dry run, confirmations and rollback. |

Rules that keep you safe:

- The **owner** keystore and its password should not sit on the node server together. If they must for a while, keep the password in a root-only file (`chmod 600`) and read it with `--password "$(cat …)"`, so it never shows on screen or in shell history.
- CLI wallets have **no seed phrase**. Back up `/root/.genlayer/keystores/` plus the passwords to two places that are not this server.

## 6. Incident playbook

| Symptom | First move | Then |
|---|---|---|
| ntfy: **DOWN** | `systemctl status genlayer-node` and the last 100 log lines | Match the error against `TROUBLESHOOTING.md`. If it crash-loops on a config or GenVM error, stop it (`systemctl stop`) so it doesn't spin. |
| ntfy: **STALLED** | Check whether the box is alive (`uptime`, `df -h`, `free -h`) | Check RPC reachability. A `401` means the Conduit key is wrong or expired. Then restart once. |
| Contracts fail: `WEBDRIVER_UNAVAILABLE` | `docker restart genlayer-node-webdriver` | If it recurs, check memory pressure. Chrome is usually the first thing the OOM killer hits. |
| `genvm interpreter path is stale` | Re-run `setup.py` from `/opt/genlayer/<version>` | Restart the node |
| Server unreachable | Provider console: is it running? | If you run the failover kit, the standby fences the primary before it takes over. Don't power the primary back on until you've run `clarke-failback`. |
| Validator shows **banned** | Don't keep restarting | Read `validator-info`, note the ban-until epoch, and fix the root cause (usually downtime) before the ban lifts. |

## 7. Stake and delegation housekeeping

```bash
V=$(cat /root/.gl-validator)
genlayer staking validator-info $V --network testnet-clarke
genlayer staking epoch-info --network testnet-clarke
# top up self-stake (owner wallet):
genlayer staking validator-deposit $V --amount 1000gen --account owner \
  --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

- The self-stake minimum to be active is **42,000 GEN**. The delegator minimum is **42 GEN**.
- New deposits show as **pending** until the epoch logic activates them, so check `validator-info` and `epoch-info` before you assume new stake counts.
- Keep your public profile current with `genlayer staking set-identity`. It **replaces** the whole identity, so always pass every field.

## 8. Change log template

Keep a one-line log on each server (`/root/CHANGELOG`):

```
YYYY-MM-DD  v0.6.1  set on-chain identity (moniker, logo, site)
YYYY-MM-DD  v0.6.1  installed patchelf, re-ran GenVM setup from real dir (stale interpreter fix)
```

A short history makes the next incident much faster to diagnose.
