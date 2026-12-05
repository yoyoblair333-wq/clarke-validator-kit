# Module 7. Start, read the logs, see yourself from outside

**Time box: 35 minutes.**

## Goal

The node is running under systemd. You can tell a healthy start from a broken one by reading the journal, you have checked the node from the inside (health, RPC, sync) and from the outside (the Clarke dashboard with `?watch=`), and your owner wallet is linked in the GenLayer Portal so your days as a validator count.

## Why it matters

"It's running" and "it's working" are different things. Every failure in this course looks like a running service from the outside. The journal tells you which one you have in about a minute, if you know which lines to look for.

## Steps

1. **Start it and follow the log:**

   ```bash
   systemctl start genlayer-node
   journalctl -u genlayer-node -f
   ```

   A healthy first start shows GenVM precompiling (a few minutes the first time), then lines such as `all metrics collectors started successfully` with `mode=validator network=clarke`. Press Ctrl+C to stop following; the node keeps running.

2. **Know the four bad lines.** If you see one of these, go to the matching lab drill:

   | Log line contains | Cause | Lab drill |
   |---|---|---|
   | `genvm interpreter path is stale` | setup run through the symlink, or tree moved | 1 |
   | `patchelf is not on PATH` | package missing when setup ran | 2 |
   | `WEBDRIVER_UNAVAILABLE` | headless Chrome hung in the webdriver container | 3 |
   | `401 Unauthorized` | no Conduit key for the WebSocket | 4 |

3. **Check from the inside:**

   ```bash
   systemctl status genlayer-node
   journalctl -u genlayer-node -n 50 --no-pager
   curl -s http://localhost:9153/metrics | grep genlayer_node_
   ```

   `/health` and `/metrics` are on the ops port, 9153. For the full picture, run glv-doctor from the kit folder. It is read-only and its output holds no keys, addresses or IPs, so you can paste it into a support channel:

   ```bash
   sudo python3 tools/glv-doctor/glv_doctor.py
   ```

4. **See yourself from outside.** Open the Clarke network dashboard with your validator wallet pinned:

   `https://yoyoblair333-wq.github.io/clarke-network-dashboard/?watch=<VALIDATOR_WALLET>`

   `?watch=` takes a comma-separated list, and matches the validator wallet, its owner or its operator, so `?watch=<VALIDATOR_WALLET>,<OWNER_ADDRESS>` works too. Your row moves to the top with a "watching" tag.

5. **Link the owner wallet in the Portal.** The Portal recognises your node through the **owner** wallet. Under **Manage wallets → Add wallet**, add it and sign with the owner. If your owner lives in the CLI, that means importing `owner.json` into MetaMask (Import account → JSON file → password). That puts a second copy of the owner key on your computer, so treat that computer accordingly. Days start counting from when the wallet is linked; they are not backdated. The older "Linked operators" section was removed, so don't look for it.

   If the Validator Journey card says "Running node not confirmed" after that, there are two things to know. Confirmation follows uptime points, so a new node needs time to earn its first one. On my two nodes the real cause was monitoring: metrics never reached GenLayer's monitoring. That is module 8.

## Exercise

**Read a minute of your log and classify it.** Run `journalctl -u genlayer-node -n 50 --no-pager` and sort the lines into three piles: startup and sync, normal work, and anything with `ERR` or `WRN`. For each `ERR` line, either match it to the table in step 2 or write down the first five words to ask about in your support group.

**Expected result:** on a healthy node, no line from the step 2 table, and `mode=validator network=clarke` somewhere in the startup lines. On the dashboard, your validator's row is at the top with the "watching" tag.

## Self-check

```bash
sudo bash course-check.sh --module 7
```

Expected last line:

```text
=> Module 7: PASS
```

It reuses glv-doctor's `node.running`, `node.logs`, `rpc.local`, `ops.health`, `node.sync` and `ops.metrics`, and counts the four bad lines above in the last 300 journal lines (it prints counts, never the lines).

## Quiz

1. `systemctl status` says `active (running)`. Name two failures from this course that would still look like that.
2. Which wallet does the Portal use to recognise your node, and how do you link it?
3. What does `?watch=` on the dashboard accept?

Answers: [`../ANSWERS.md#module-7`](../ANSWERS.md#module-7).

Official reference: genlayer-docs `a171ba9`, `pages/validators/setup-guide.mdx`, "Running the node"; `pages/validators/monitoring.mdx`, "Accessing Metrics".
