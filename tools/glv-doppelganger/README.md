# glv-doppelganger

A check that runs before your validator node starts and refuses to start it if another copy of the same validator is already signing.

The common way to end up with two copies is not a failover bug. It is a forgotten machine: the old server left running after a migration, a snapshot restored and started by mistake, a test box with a copy of the operator keystore. The kit's [`failover/`](../../failover) fences the copies it knows about. Only the chain can see the ones you forgot. This tool reads the chain.

It is read-only. It sends six read methods to the chain RPC and nothing else, never opens `node.env`, a keystore or a password file, and sends no transaction.

Pre-registration: [PREREG.md](PREREG.md), sha256 `ce9a5606d9bdb3402ff4572f12235189f2eeecd42c4b96d73b6b0c63ba03f126`, committed and pushed (commit `e9db95e4`) before any code in this folder.

## What it looks for

While your node is stopped, it watches the chain for a window and looks for three things done in your validator's name:

| Signal | What it means |
|:--|:--|
| **S1 nonce** | Your operator address's nonce went up. Something signed a transaction with your operator key. |
| **S2 vote** | A `VoteCommitted`, `VoteRevealed`, `TribunalAppealVoteCommitted` or `TribunalAppealVoteRevealed` event names your validator (wallet or operator address). |
| **S3 duty done** | Your validator was given a duty in the window (leader, committee member, appeal validator, replacement) and the duty got done anyway: a vote for that transaction, or a leader receipt sent from your operator. |

A transaction your own node sent before it stopped can land a few seconds later. Its hash is in your node's journal, so it counts as **own-late**, not foreign.

## The answer

| Answer | Exit | When |
|:--|:--|:--|
| **START** | 0 | Nothing acted for your validator, and at least one duty fell in the window (so the quiet is meaningful). |
| **WAIT** | 1 | Not proven safe yet: your node is already running; the chain RPC failed; only your own late transactions showed up; activity only in the settle period; or no duty fell in the window. |
| **REFUSE** | 3 | Something else acted for your validator. You get an urgent phone alert through the kit's ntfy topic. |

Exit 2 means bad arguments or no configuration. Every answer comes with its evidence: block, transaction hash, event and consensus transaction id.

Example, from synthetic history seed 1 with a second signer spliced in:

```
glv-doppelganger 0.1.0 - is another copy of this validator signing?

Answer: REFUSE (foreign_activity)
Validator 0x5a1d...0a11, operator 0x0be4...0b22
Window: 460 s (2 x longest gap between own duties over 7 days, longest gap 230 s; own duties in 7 days: 8852)
Watched blocks 302614 to 302748, 28 polls, duties assigned in the window: 2
Evidence:
  [foreign, window] S2+S3+S1 VoteCommitted block 302747 tx 0x39c88902f89bfb4d19954c4fb177bfa66c4e2f63eddca469e7fed810bf91e76f txId 0xd8e9d0e36e008f44916664afb283dbecd162e118400b0de3d922f7339aa75d99

Something else is acting for this validator. Find and stop the other copy before starting this one.
Nothing was sent to the chain. No key was read.
```

## How long it watches

The window comes from the chain, not a guess. The tool reads the last 7 days of votes naming your validator, finds the longest gap between them, and watches for twice that, at least 1 minute and at most 15 minutes. A validator that votes every few minutes gets a window of a few minutes. With no vote history it watches the full 15 minutes. `--window SECONDS` overrides it.

Why twice the longest gap: a copy that is running gets duties on the same schedule you do. Within two of your longest quiet stretches it will almost certainly have to act, and acting is what the chain records.

## Install

Nothing to build: one Python file, standard library only (Python 3.8+).

```bash
cd clarke-validator-kit && git pull
sudo install -D -m 755 tools/glv-doppelganger/glv_doppelganger.py /usr/local/lib/glv-doppelganger/glv_doppelganger.py
```

Try it by hand first, while the node is stopped (it answers WAIT if the node is running):

```bash
sudo python3 /usr/local/lib/glv-doppelganger/glv_doppelganger.py
```

It reads the chain RPC address and your two addresses from `/opt/genlayer/current/configs/node/config.yaml`. Override with `--config`, `--rpc`, `--validator`, `--operator`.

### Run it before every start (systemd)

On a single server:

```bash
sudo install -D -m 644 tools/glv-doppelganger/systemd/genlayer-node.service.d/doppelganger.conf \
  /etc/systemd/system/genlayer-node.service.d/doppelganger.conf
sudo systemctl daemon-reload
```

This adds an `ExecStartPre=` line to `genlayer-node.service` without editing the unit. START lets the node start. WAIT fails the start and `Restart=always` runs the check again 10 seconds later. REFUSE alerts, holds for 10 minutes (`--refuse-hold 600`) and then fails the start, so the check repeats about every 10 minutes and keeps refusing until the other copy is gone. To stop the loop: `sudo systemctl stop genlayer-node`. The start timeout is raised to 30 minutes because the window can be 15.

To remove it: `sudo rm /etc/systemd/system/genlayer-node.service.d/doppelganger.conf && sudo systemctl daemon-reload`.

### On a failover standby

```bash
sudo install -D -m 644 tools/glv-doppelganger/systemd/genlayer-node-standby.service.d/doppelganger.conf \
  /etc/systemd/system/genlayer-node-standby.service.d/doppelganger.conf
sudo systemctl daemon-reload
```

`failover-watch.sh` promotes the standby with `systemctl start genlayer-node-standby`, so the check runs on every promotion with no change to the script. If the check does not say START, the start fails, the script's existing "promotion failed" alert fires, and the next cron run tries again. The standby drop-in adds `--settle 60`: the fenced primary's last transactions can land just after the fence, so activity in the first 60 seconds means WAIT, not REFUSE.

### Alongside a running node (`--watch`)

```bash
sudo python3 /usr/local/lib/glv-doppelganger/glv_doppelganger.py --watch
```

Every 10 seconds it reads new votes naming your validator. A vote whose transaction hash does not appear in your node's journal within 2 minutes (`--grace`) was not sent by your node: urgent alert, once per transaction. Run it under `tmux` or as its own service.

## Costs and limits

- **Starting takes longer.** Every start waits for the window, up to 15 minutes, and your node misses any duty given to it in that time. The docs say a missed duty can mean rotation and idleness strikes, and three strikes in an epoch exclude the validator for that epoch and the next (`slashing.mdx:15`, `:21`, genlayer-docs `264e880`). Weigh that against the risk you are guarding. If you only want the guard on failover, install only the standby drop-in.
- **A quiet window proves little.** Votes only come when your validator is in a committee. If no duty fell in the window, the answer is WAIT, not START. `--allow-quiet` changes that, at your risk. A validator that is not active yet gets no duties, so it will WAIT until you pass `--allow-quiet`.
- **The journal is the reference for "my own".** The tool takes every `0x` + 64-hex string in the node's journal (last 7 days) as a hash your node sent. If your node does not log the hashes of the transactions it sends, a late transaction of your own shows as foreign and the answer is REFUSE. The live check below tells you which case you are in. `--sent-log FILE` uses a file instead.
- **The window's longest gap is measured, not exact.** It re-reads exact timestamps for the five largest gaps by block count. On the synthetic histories it came out 0 to 5 seconds under the true value (window 456 to 468 s).
- **Penalties.** Whether two live copies are slashed, or only spoil each other's nonces, is not documented. This README does not claim a penalty. The harms it can cite are missed duties, strikes, and the slash for failing to reveal a committed vote (`slashing.mdx:15`).
- **Docker installs.** The "is my node running" check reads the systemd unit (`--unit`). If you run the node as the docs' Docker container, stop the container yourself before running the check.
- **Failover with overlapping cron runs.** While the check runs inside `systemctl start`, the next minute's `failover-watch.sh` run waits on the same start job, so you may get the promotion alert more than once.

## Results

Judged against [PREREG.md](PREREG.md) section 3 on 30 seeded synthetic chain histories (7 days of votes, 1 to 3 second blocks, our validator plus five others), served by a fake JSON-RPC server in [`sim/`](sim). The real chain was not reachable from the build machine.

| Hypothesis | Result |
|:--|:--|
| **H1** clean histories, nothing else running: START every time | **30 of 30 START** (0 WAIT, 0 REFUSE). Supported. |
| **H2** second signer spliced in: REFUSE every time, within one duty interval of its first transaction | **30 of 30 REFUSE**, all within one duty interval (detection 1 to 9 seconds after the first foreign block, median 5; duty interval about 230 s). 10 of 10 for each kind: votes from our operator (S1+S2+S3), leader duty only (S1+S3), vote events only with our nonce unchanged (S2+S3). Supported. |

Every row is in [`results/h1h2.json`](results/h1h2.json). Each run sent 124 to 396 read calls and 0 transactions.

Controls, all passing (`tests/`, 45 tests):

| ID | Case | Expected |
|:--|:--|:--|
| NC1 | only other validators' votes, one with a look-alike address | START |
| NC2 | our own vote, sent before the stop, mined 20 s after | WAIT, not REFUSE |
| NC2b | our in-flight transaction lands with no visible transaction | WAIT |
| NC3a/b/c | RPC fails everywhere / half way / on the history read | WAIT, never START |
| NC4 | no duty in the window | WAIT; START with `--allow-quiet` |
| NC5 | local node running | WAIT, no chain read |
| NC6 | foreign vote only in the settle period | WAIT; REFUSE without `--settle` |
| P1 to P5 | operator transaction alone; vote naming the operator address; leader duty done; foreign vote then RPC failure; nonce rise with nothing found | REFUSE |
| W1 to W3 | watch: own vote; foreign vote; hash logged 60 s late | no alert; one urgent alert after 2 min; no alert |

Also tested: only the six read methods are ever called and write methods are refused before sending; `node.env`, `.env`, keystore, password and key files are refused; the only file opened is `config.yaml`; no planted secret reaches any output; window cap, floor, override and the 7-day edge; the event topics equal keccak-256 of the ABI signatures.

## Real-chain check (for the operator, about 15 minutes, read-only)

Not run yet. Until it is, the tool has only been run against synthetic chains. Do this on the **standby** server, whose node is stopped while the primary runs. Because the primary is a live copy of the same validator, the correct answer there is **REFUSE**: this is the real-chain test that the guard sees a second signer. Nothing below changes the server, writes a file, or sends anything to the chain or your phone.

1. Log in to the standby server.
2. Confirm the standby node is stopped: `systemctl is-active genlayer-node-standby` should print `inactive`.
3. Confirm the primary is running (from your usual dashboard or `ssh` to the primary: `systemctl is-active genlayer-node` prints `active`).
4. Count transaction hashes in the standby's journal: `journalctl -u genlayer-node-standby --since -7d -o cat --no-pager | grep -cE '0x[0-9a-fA-F]{64}'`. Note the number (0 is normal on a standby that has never run).
5. Run the check straight from GitHub, without saving a file and without a phone alert:
   `curl -fsSL https://raw.githubusercontent.com/yoyoblair333-wq/clarke-validator-kit/main/tools/glv-doppelganger/glv_doppelganger.py | sudo python3 - --unit genlayer-node-standby --no-alert`
6. Wait. It first reads 7 days of history (can take a few minutes), then watches for the window (up to 15 minutes). It stops early as soon as it sees the primary act.
7. Copy everything it printed from `Answer:` down. Addresses are shortened and transaction hashes are public.
8. Optional, on the **primary**: count hashes in its journal: `journalctl -u genlayer-node --since -1h -o cat --no-pager | grep -cE '0x[0-9a-fA-F]{64}'`. If this is 0, the node does not log its own hashes; `--watch` would then flag every vote, so do not use watch mode on that server.

What the result means:

| You see | Meaning |
|:--|:--|
| `REFUSE (foreign_activity)` with S2 evidence | Works on the real chain. The evidence line shows whether the vote events name the wallet or the operator. |
| `REFUSE` with S1 or S3 only | Works; the vote events do not name the addresses in `config.yaml` (send the evidence lines, this needs a look). |
| `WAIT (quiet_window)` | No duty fell in the window; run it again later. |
| `WAIT (rpc_error)` | The public chain RPC refused a call; send the "Chain RPC problem" line. |
| `START` | Not expected while the primary runs: send the whole output. |

## Verify

From a fresh shell (Python 3.8+, pytest optional):

```bash
cd tools/glv-doppelganger && python3 verify.py
```

It checks the PREREG hash and that `PREREG.md` was committed alone before the code, `MANIFEST.sha256`, the event topics (with its own keccak-256), that only read methods exist, file hygiene, the test suite, and reruns 6 of the 60 H1/H2 runs and compares them with `results/h1h2.json` (`--full` reruns all 60, about 7 minutes). `--sources <genlayer-networks checkout>` also checks the signatures against the pinned Clarke ABI. Checks whose inputs are missing are SKIP, not FAIL. It passes from a clean `git archive` of this folder. To rerun the bench on its own: `python3 bench/h1h2.py --check`.

## Deviations from PREREG.md

- **D1. No `RestartPreventExitStatus=`.** PREREG 2.5 planned `RestartPreventExitStatus=2 3` so systemd would not retry after REFUSE. Whether systemd applies that setting to an `ExecStartPre=` exit status (rather than only the main process's) could not be confirmed, so the drop-ins do not rely on it. Instead the new `--refuse-hold 600` flag holds a REFUSE for 10 minutes before exiting, which turns the retry loop into one check (and one alert) about every 10 minutes. The decision table is unchanged.
- **D2. Test count.** PREREG section 4 lists the controls; the suite also has extra cases (NC2b, NC3c, P2b, P3b, scan cap, alerts, hold), all passing. No listed control was dropped.

The premise corrections declared up front are in PREREG section 1: genlayer-docs `264e880` used for `a171ba9`, and `setup-guide.mdx:879` does say "Never run both nodes with the same operator simultaneously".

## Draft docs paragraph

For `pages/validators/setup-guide.mdx`, after "Never run both nodes with the same operator simultaneously":

> **Check before you start a second machine.** A forgotten copy (an old server after a migration, a restored snapshot, a test box with the operator keystore) keeps signing for your validator, and both copies send transactions with the same operator key, so they compete for the same nonces. Your new node cannot see the old one, but the chain can: while your node is stopped, watch the consensus contract for `VoteCommitted` or `VoteRevealed` events naming your validator and for a rise in your operator address's nonce. If either appears while your node is down, another copy is running. Find it and stop it before you start. Watch for longer than your validator's usual gap between duties, because a quiet window proves nothing if no duty fell in it.

## Files

| Path | What |
|:--|:--|
| `glv_doppelganger.py` | the tool |
| `systemd/genlayer-node.service.d/doppelganger.conf` | drop-in for the main node |
| `systemd/genlayer-node-standby.service.d/doppelganger.conf` | drop-in for the failover standby |
| `sim/fakechain.py`, `sim/synth.py` | fake JSON-RPC chain with a virtual clock; seeded synthetic histories |
| `tests/` | controls and unit tests (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest`) |
| `bench/h1h2.py`, `results/h1h2.json` | H1 and H2 runs |
| `PREREG.md`, `verify.py`, `MANIFEST.sha256` | pre-registration, checker, file hashes |
