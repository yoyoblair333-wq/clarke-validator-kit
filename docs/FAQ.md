# Clarke Validator FAQ

These are the questions new GenLayer Clarke validators keep asking in Telegram and Discord. Each answer comes from running two Clarke validators ("ForeignRiches Capital | I" and "| II") and fixing the problems for real. Commands assume the GenLayer CLI and the node installed under `/opt/genlayer`, which is the layout [`install.sh`](../install.sh) creates.

If something here is wrong or out of date, please open an issue or a PR. That's how this FAQ stays useful.

**Contents**
1. [Staking and activation](#staking-and-activation)
2. [Wallets and keys](#wallets-and-keys)
3. [Getting the node running](#getting-the-node-running)
4. [Keeping it running](#keeping-it-running)
5. [Portal and points](#portal-and-points)
6. [Reading the chain](#reading-the-chain)

---

## Staking and activation

### How much GEN do I need?
On Clarke the minimum **validator self-stake is 42,000 GEN**; for a delegator it's 42 GEN. Check the live values yourself:
```bash
genlayer staking epoch-info --network testnet-clarke
```

### I don't have 42,000 GEN. Can I still register?
Yes. Clarke's team asked operators to **join with a small stake first** (we joined with 50 GEN), get the node running, and then ask for a top-up in your validator support group. The join works below the minimum; the validator just won't be selected until its self-stake reaches 42,000.
```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

### The top-up landed in my owner wallet, but my stake didn't change.
Funds sent to the **owner wallet** are just a balance. You still have to deposit them into the validator:
```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```
Keep about 10 GEN in the owner wallet for fees.

### `validator-deposit` does nothing, or hangs at a password prompt.
In some terminals the keystore password prompt never accepts input. Pass the password through the `--password` option, read from a root-only file so it never appears on screen or in your shell history:
```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```
If you run it over SSH from Windows PowerShell, put the remote command in **single quotes** so PowerShell doesn't expand `$( )` itself.

### I staked 42,000 GEN. Why does my validator still show "joined" and not "active" or "selectable"?
Clarke is still in **epoch 0, the genesis epoch**. Deposits made in epoch 0 count immediately, but **no validator becomes selectable until epoch 0 ends**. Epoch 0 has a long minimum duration (`epochZeroMinDuration`). Everyone is in the same position. Check your numbers with:
```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```
"Self-stake meets the current minimum" plus "not banned" means you're set.

### Can one person run more than one validator?
At the time of writing the team hadn't confirmed a per-person limit; the question is open in the support tracker. Each validator needs its own owner wallet, operator wallet, server and 42,000 GEN self-stake, and the team only tops up a validator after it is registered and linked.

---

## Wallets and keys

### What are the owner, operator and validator wallet?
| Wallet | What it is | Who holds the key |
|---|---|---|
| **Owner** | Controls the stake: join, deposit, withdraw, set identity | You (CLI keystore or MetaMask) |
| **Operator** | Signs consensus votes; lives inside the node | The node's keystore |
| **Validator wallet** | A contract created by `validator-join`; your stake and identity live here | No key. It's controlled by the owner |

### Is there a seed phrase?
Not for CLI-created wallets. **Recovery is the keystore JSON file plus its password**, so back up both, somewhere off the server (a USB stick, a password manager). If the server dies and you have no keystore backup, the wallet is gone.

### Is it safe to import the owner keystore into MetaMask?
It works (MetaMask → Import account → JSON file → password), and it's how you link the owner wallet in the portal. It does put a second copy of the key on your PC, so treat that PC accordingly. The operator key should stay in the node.

### My Conduit or LLM API key showed up in a screenshot. Does it matter?
Rotate it: create a new key, replace it on the node, and restart the node. Keys belong in `/opt/genlayer/node.env` (mode 600), entered with hidden input, never typed on screen. The kit's `setkey.sh` / `setllm.sh` helpers do this.

---

## Getting the node running

### The node can't import keys or join: `401 Unauthorized` from the chain RPC.
The node's chain connection needs **your own RPC key**. The public RPC works for the CLI over HTTP, but the node's WebSocket connection needs a key. Create one at app.conduit.xyz → Nodes → Create API key, set `provider: conduit` in `config.yaml`, and put the key in `node.env` as `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY`. Then restart the node.

### Contracts fail with "GenVM internal error".
Usually one of these three:
1. **No LLM provider key.** Add at least one key (OpenRouter, Heurist, Comput3, Chutes…) to `node.env` and restart.
2. **The webdriver container is hung** (`WEBDRIVER_UNAVAILABLE` in the logs). See the next question.
3. **Stale GenVM paths after an upgrade.** `genlayer-node v0.6.1` can crash on start with a stale interpreter path: run GenVM's `setup.py` from the **real** version directory (`/opt/genlayer/v0.6.1`, not the `current` symlink), and `apt-get install patchelf` first. Details: [Issue #1](https://github.com/yoyoblair333-wq/clarke-validator-kit/issues/1).

### `WEBDRIVER_UNAVAILABLE`: the webdriver container says "unhealthy".
The headless-Chrome container (`genlayer-node-webdriver`) can hang for days while its health check fails, and nothing restarts it. Fix it now:
```bash
docker restart genlayer-node-webdriver
```
To stop it happening again, install the kit's watchdog (a cron job every 5 minutes that restarts the container when it's unhealthy). Details: [Issue #2](https://github.com/yoyoblair333-wq/clarke-validator-kit/issues/2).

### How do I make the node start on boot and restart if it crashes?
Use a systemd unit with `Restart=always`, then `systemctl enable --now genlayer-node`. [`systemd/`](../systemd) has the unit file.

### Which server size do I need?
Our two nodes run on 8 vCPU / 16 GB Hetzner machines in Helsinki without trouble. A smaller box can work, but GenVM plus the browser container is heavier than a typical EVM node.

---

## Keeping it running

### How do I get alerted when my node goes down?
[`scripts/`](../scripts) has a monitor that runs every 5 minutes and sends a push alert to your phone (via ntfy.sh) when the node is down or stalls (no log line for 15 minutes), and again when it recovers. Install the ntfy app and subscribe to your own random topic name. **The limit:** if the whole server dies, the monitor dies with it. Add an outside check (or the team's `/status` command in your support group) for that.

### I rebuilt my server and SSH says "REMOTE HOST IDENTIFICATION HAS CHANGED".
Expected after a rebuild. Remove the old fingerprint, then reconnect:
```bash
ssh-keygen -R <SERVER_IP>
```

### Windows says my SSH key has "UNPROTECTED PRIVATE KEY FILE".
Restrict the key file to your user:
```powershell
icacls <path-to-key> /inheritance:r
icacls <path-to-key> /grant:r "$($env:USERNAME):(R)"
```

### I'm locked out of SSH entirely.
Use your host's web console (Hetzner: project → server → Console). It logs you in as root without the key. From there, add a new public key to `/root/.ssh/authorized_keys`. Note that Hetzner's console usually doesn't support paste, so type slowly.

### Can I run a standby node for failover?
Yes, but **never run two nodes with the same operator key at the same time**: that's double-signing. The kit's [`failover/`](../failover) design fences the primary (stops and masks it, or powers it off through the host API) before the standby takes over.

---

## Portal and points

### The portal says no running node matches my linked wallets.
The portal recognises your node through the **owner wallet**. Link it under **Manage wallets → Add wallet** and sign with that wallet (that's why you may need the owner keystore in MetaMask). Days only start counting once it's linked; they aren't backdated.

### "Linked operators" doesn't appear in my profile.
That section was removed. Link the **owner** wallet as above instead.

### My node is running but the journey says "RUNNING NODE NOT CONFIRMED".
Confirmation follows uptime points. Your account graduates once the node earns its first uptime point. If it's been running for days with the owner linked, ask in your validator support group.

### The portal rejects my evidence link as "already submitted".
Each contribution needs its own evidence URL. Link a specific file, issue or page rather than reusing a repo's front page.

---

## Reading the chain

### Why do Clarke explorers show votes when Clarke is still at epoch 0?
Because **chain 4221 hosts more than one GenLayer deployment**: Clarke, Bradbury and at least one more share the same chain and the same RPC, each with its own staking and consensus contracts. Most of the live consensus traffic today belongs to Bradbury. The [Clarke Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html) tags every address and vote by deployment. Its [README](https://github.com/yoyoblair333-wq/clarke-network-dashboard/blob/main/explorer/README.md) lists the contract addresses for each one.

### Where do I see my validator's stake, rank and status?
- Explorer: search your validator's name, or open `#/address/<validator wallet>`.
- Dashboard: https://yoyoblair333-wq.github.io/clarke-network-dashboard/ (add `?watch=<your validator>` to pin it).
- CLI: `genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke`.

### The public RPC keeps returning "rate limit" (-32017).
It throttles bursts. Space out requests, retry with backoff, or use your own Conduit key for anything heavy.

---

*Maintained by Blair White / ForeignRiches Capital. Last reviewed 2026-12-02.*
