# glv-chaos

Chaos experiments for **one GenLayer validator that you run yourself**. It works like Netflix's Chaos Monkey, scoped to a single node. Each experiment breaks one thing on purpose, for a fixed time, and checks whether the node and this kit's self-healing recover. The report says how fast that happened.

**Status:** tested against a simulated host and mock binaries (145 tests, see Tests). On a live validator it has run **only as a dry run**, once (see "First live dry run"). No fault has been injected on a live validator yet. Start with the dry run, which changes nothing (see "First run").

## Why

This kit claims that it heals itself. The watchdog restarts a hung webdriver, systemd restarts a crashed node, ntfy sends an alert when the node goes down, the monitoring pack raises alerts, and the LLM chain falls back to another provider. Most operators never check these claims until a real outage does it for them. glv-chaos checks them on a day you choose, one fault at a time, with a rollback ready before anything breaks.

## Experiments

| Experiment | Fault | Kind | Risk | What it tells you |
|---|---|---|---|---|
| `metrics-port-blocked` | iptables DROP from Docker's range to port 9153 (the ufw incident) | held 10 min | low | Whether anything notices when metrics stop (glv-doctor reads ufw, not raw iptables, so it is expected not to) |
| `webdriver-crash` | `kill -KILL` of the webdriver's main process, from the host | one-shot | low | Whether Docker's restart policy or the watchdog brings it back, and how fast |
| `webdriver-hang` | `docker pause` (container "running" but frozen) | one-shot | low | Whether the watchdog catches the hang it was written for |
| `webdriver-stop` | `docker stop` | one-shot | low | Whether the watchdog treats a stopped container as missing |
| `llm-provider-down` | iptables REJECT to one LLM backend's addresses | held 10 min | medium | Whether GenVM really falls back to another provider |
| `llm-rate-limited` | one backend pointed at a local stub that answers 429 | held 10 min | high | What GenVM does with a rate-limited provider |
| `disk-fill-critical` | one `fallocate` file until 9% free | held 5 min | medium | Whether your alerts fire before a full disk stops the node |
| `rpc-slow-link` | tc netem: 300 ms ±50 ms, 2% loss, to the chain RPC addresses only | held 10 min | medium | How much latency the node absorbs before it falls behind |
| `cpu-saturation` | stress-ng at 90% on every core | held 5 min | medium | Whether the node keeps up when it has to share the CPU |
| `node-restart` | `systemctl restart genlayer-node` | one-shot | medium | Your real restart cost, to plan upgrades and the failover threshold around |
| `clock-skew` | NTP paused, clock +45 s (needs `--allow-clock-skew`) | held 5 min | high | Whether the node and your monitoring tolerate a wrong clock |

*One-shot* faults are injected once, and then the harness waits to see whether self-healing fixes them. *Held* faults stay on for the experiment's `duration_s`, after which the harness removes them and measures recovery.

Experiments are YAML files in `experiments/`. A file picks one fault from a fixed library and sets its checked parameters. **It cannot contain a command.**

```yaml
name: webdriver-crash
fault: {type: webdriver-kill, duration_s: 0}
steady_state:                 # the hypothesis: must hold before, and again after
  - {probe: node_active}
  - {probe: webdriver}
  - {probe: blocks_behind, max: 5}
detectors:                    # "did the kit notice?" signals; the first one sets time to detect
  - docker_restart
  - watchdog
  - {prometheus_alert: WebdriverContainerMissing}
expect: {recover_within_s: 360, max_failed_submissions: 0}
observe: {interval_s: 5, stable_for_s: 30}
limits: {hard_limit_s: 600}
abort_if: {node_down_s: 60, blocks_behind: 100}
```

## How a run works

```
guards (read-only)  ->  refuse? stop here, nothing changed
write rollback.sh + state.json, take the lock
arm dead-man: systemd-run --on-active=<hard limit + 60 s> /bin/bash rollback.sh
inject  ->  observe every interval_s:
              probes (steady state, "during" probes), detectors, abort conditions
              held fault: remove it at duration_s
              one-shot fault: wait for self-healing until recover_within_s, then repair
            until steady state has held for stable_for_s, or the hard limit
rollback (always)  ->  disarm dead-man  ->  verify the host is clean  ->  report
```

## Safety

**Nothing changes unless you ask twice.** `run NAME` is a dry run. It runs the guards, prints the exact inject and rollback commands, and changes nothing. It writes no files and starts no units. Only `run NAME --i-understand` injects. There is no "run all" and no pattern matching: you name one experiment.

**A fixed fault library and one command gate.** Every command passes through `check_argv` before it runs:

- Only these programs are allowed: docker, systemctl, systemd-run, journalctl, iptables, ip6tables, tc, ip, df, fallocate, rm, cp, sha256sum, kill, timedatectl, date and stress-ng. python3 may run only this tool or glv-doctor.
- Any argument naming a secret is refused: `node.env`, keystores, `~/.genlayer`, anything with `passw` in it, the ntfy topic, `~/.ssh`, `/etc/clarke-failover.env`.
- Each program is held to the subcommands the faults need:
  - `docker`: only inspect, stop, start, pause and unpause, plus `compose -f <file> up -d`.
  - `iptables`: only `-S`, plus `-I` and `-D` of rules tagged `glv-chaos:<run>`, so the tool can never delete one of your own rules.
  - `systemctl`: only the node and `glv-chaos-*` units, and never `mask` or `kill`.
  - `systemd-run`: only `glv-chaos-*` units.
  - `rm` and `fallocate`: only files the harness created.
  - `cp`: only restores a backup from the state directory.
  - `kill`: never PID 1 or lower.
- The tests check 24 dangerous commands against this gate.

**Never touches keys.** The tool never reads `node.env`, keystores or passwords. Even glv-doctor, when it runs as a detector, runs with `--no-env-scan`. The `llm-rate-limited` experiment changes only one backend's `host:` line. Keys stay as `${ENV[...]}` references, and the stub logs the method, path and status but never headers. If the LLM config contains a literal key (llm-chain finding L01), the experiment refuses to run, so the tool never makes a backup of a file that contains a key. Reports hold no keys, no wallet address and no IP address of yours, so you can paste them into a support channel.

**Guards.** Live runs refuse unless all of these pass:

| Guard | Refuses when | Override |
|---|---|---|
| `root` | not root | no |
| `lock` | another run is in progress or was not rolled back | no |
| `standby` | `genlayer-node` is masked or `/etc/clarke-failover.env` exists, so this is a failover standby or a fenced primary | no |
| `failover` | a standby watches this node (`clarke-failover` key in `authorized_keys`) and the experiment may keep the node down for `(threshold−1)` minutes or longer. Otherwise the run aborts before the standby would promote. | `--override failover` |
| `epoch` | the epoch started less than 10 min ago, or the next epoch can begin within the hard limit + 30 min, or the minimum epoch length has already passed (the next epoch can begin at any block), or an epoch transition is in progress, or the epoch cannot be read | `--override epoch` |
| `activity` | the node is working on a round: no free GenVM permits, or consensus submissions or GenVM executions in a 10 s sample. "Unknown" (counters missing) also refuses. Passes, with that reason, whenever the validator is verifiably not in the selectable set, since it then has no duties. | `--override activity` |
| `budget` | an earlier run this epoch carried an **elevated** strike risk | `--override budget` |
| `baseline` | the steady-state hypothesis does not hold before the fault | no |
| `deadman` | `systemd-run` is missing, so no dead-man timer can be armed | no |
| fault-specific | tool missing; the provider shares an address with the chain RPC, ntfy or your SSH session; the interface already has custom tc shaping; your SSH client is a netem target; the disk is already below target, or the fill would leave less than 2 GiB; clock without `--allow-clock-skew`; skew above 300 s | no |

`genlayer_node_genvm_permits_current` counts **free** permits: the Foundation's dashboards label it "Free GenVM execution slots", and their alert fires at 0. The node exports no capacity metric. On a live idle node it read 13 while `genvm.permits` was 32. So "in use" is never computed from it; only 0 counts as busy.

The epoch guard reads the staking contract (`0x711d…ffce2`, testnetClarke in genlayer-js) with `eth_call`, in the same way as `genlayer staking epoch-info`. It reads `epoch()`, `epochMinDuration()`, `epochZeroMinDuration()` and `epochOdd()`/`epochEven()` for the epoch start. Whether your validator is selectable comes from `selectableValidators()` and your address in `/root/.gl-validator`. The address is never printed. Function selectors are computed with keccak-256 in the tool (tests check known vectors), not copied by hand.

Requests carry a `glv-chaos/<version>` User-Agent, because the public RPC answered Python's default agent with HTTP 403 on a live server. If the call still fails, the tool retries once with the agent the genlayer CLI sends. If that fails too, it falls back to the CLI itself, which can only run two read-only commands:

- `genlayer staking epoch-info --network testnet-clarke`;
- `genlayer staking active-validators --network testnet-clarke`.

The tool parses the CLI output in the 0.40.3 format: "Current Epoch: N (started … ago)" and "Next Epoch: in … | N/A | Next epoch started". The CLI shows times to the minute, which the guard's margins absorb. If both routes fail, the guard says UNKNOWN, and UNKNOWN refuses a live run.

**Rollback always runs**, through four layers:

1. `finally` plus handlers for SIGINT, SIGTERM and SIGHUP in the harness.
2. The `glv-chaos` wrapper's bash `trap`. If the Python process dies, the trap runs `rollback --pending`.
3. The **dead-man timer**. Before the fault, `systemd-run --on-active=<hard limit + 60 s>` schedules the run's `rollback.sh`. If both the harness and the wrapper are killed, or the SSH session drops, systemd still rolls back. The script is written before injection, holds only idempotent steps, never starts a masked node, and logs to `rollback.log`.
4. `glv-chaos rollback --pending` (the panic button) and `rollback --all`, which also removes every `glv-chaos:` iptables rule, every `glv-chaos-*` unit and every fill file.

**Hard limits.** No experiment may run longer than 30 minutes (`hard_limit_s` ≤ 1800). The loader rejects a file whose duration + recovery + stability window does not fit inside its hard limit. Each command has a timeout. stress-ng and the stub run in transient units with `RuntimeMaxSec`. Netem is capped at 2000 ms and 30% loss, the clock skew at 300 s, and the disk fill at 5% / 2 GiB free.

**Reversible clock.** The skew is undone from a reference against `CLOCK_BOOTTIME`, which changing the wall clock does not move. Rollback therefore sets the correct time even if NTP is broken, and only then turns NTP back on (only if it was on before).

## What it measures

- **Time to detect:** the first detector to fire, counted from the injection:
  - `docker_restart`: Docker's restart count or start time changed.
  - `watchdog`: a `gl-watchdog` journal line.
  - `systemd_restart`: NRestarts went up.
  - `gl_monitor`: the kit's phone-alert state file left `up`, which means an ntfy alert was sent if a topic is set.
  - `prometheus_alert: NAME`: the alert is firing at `127.0.0.1:9090`, using monitoring-pack names.
  - `doctor: CHECK`: the glv-doctor check is warn or fail, run at most once a minute, `--offline --no-env-scan`.

  The time at which the harness's own probes first saw the fault is reported separately.
- **Time to recover:** the steady state holds for `stable_for_s`. For one-shot faults this is counted from the fault, by self-healing. For held faults it is counted from the rollback. "Fault start to steady state" gives the whole outage.
- **Votes missed:** the change in `genlayer_node_consensus_submit_total` with an outcome other than success, between the start and the end. If the metric is missing, this says "not measured" instead of zero.
- **Idleness strike risk:**
  - `none`: the validator was not selectable, so it had no duties.
  - `low`: no failed submissions, no downtime and never far behind.
  - `elevated`: failed submissions, about 15 s or more of downtime, 100 or more blocks behind, or a "during" probe broken.
  - `unknown`: the selectable status or the metrics could not be read.

  Three strikes in one epoch ban a validator for that epoch and the next. In this repo's [idleness-bans study](../../research/idleness-bans/), every Bradbury ban fell on exactly the third strike, and each strike cost 0.8% of self-stake. This is why one elevated-risk run per epoch is the default budget.

## How it fits the kit

| Kit piece | Used for |
|---|---|
| `scripts/webdriver-watchdog.sh` | the `watchdog` detector; the webdriver experiments test it |
| `scripts/gl-monitor.sh` | the `gl_monitor` detector: was a phone alert sent |
| `failover/` | the `standby` guard (never on a standby or a fenced primary); the `failover` guard caps downtime under the standby's threshold; rollback never starts a masked node |
| `tools/glv-doctor` | the `doctor:` detectors (`webdriver.health`, `host.disk`, `host.clock`, …) |
| `tools/monitoring-pack` | `prometheus_alert:` detectors use its alert names; `metrics-port-blocked` reproduces the incident its README describes |
| `tools/llm-chain` | `llm-*` experiments read the GenVM LLM config with its loader, refuse on its L01 finding (literal key), and record the try-order that GenVM will fall back through |

## First run (read-only)

On the validator, as root:

```bash
cd /root/clarke-validator-kit && git pull
sudo python3 tools/chaos/glv_chaos.py list
sudo python3 tools/chaos/glv_chaos.py run metrics-port-blocked
```

The last command is a **dry run**. It reads the node's state:

- `systemctl is-active` and `is-enabled`
- `docker inspect`
- the journal
- `/health`, `/metrics` and `gen_syncing` on localhost
- the epoch and the selectable set from the chain RPC, with `eth_call`

It waits 10 s to sample activity, then prints every guard's verdict and the exact commands a live run would use. **It changes nothing and writes no files.** If a guard would refuse, the last line says which one.

Install the wrapper to get the trap layer:

```bash
sudo ln -sf /root/clarke-validator-kit/tools/chaos/glv-chaos /usr/local/bin/glv-chaos
```

Then follow [GAMEDAY.md](GAMEDAY.md) for live runs.

## First live dry run (3 Dec 2026)

Blair ran the dry run on her first Clarke validator. The server runs Ubuntu and node v0.6.1. It was still in epoch 0 and not in the selectable set. The run used a fresh clone at commit `798fef4`:

```
glv-chaos 0.1.0  experiment metrics-port-blocked  (dry run)
  PASS     named       experiment named explicitly: metrics-port-blocked
  INFO     consent     dry run: no --i-understand, nothing will be changed
  UNKNOWN  epoch       could not read the epoch from the chain: HTTP 403
  REFUSE   activity    the node is working on a round: 19 GenVM permit(s) in use
  PASS     baseline    steady state holds (3 probe(s))
...
DRY RUN: nothing was changed. A live run would be refused by: epoch, activity.
```

It changed nothing on the server, and it found two bugs. Both refused instead of allowing, so the guards failed safe, but for the wrong reasons.

1. **The epoch read got HTTP 403.** The genlayer CLI on the same server reads the chain without trouble, so the public RPC was most likely rejecting Python's default User-Agent. Fixed: the tool now sends its own agent, retries once with the CLI's agent, then falls back to parsing `genlayer staking epoch-info` and `active-validators`.
2. **"19 GenVM permits in use" was wrong.** The tool computed `genvm.permits` (32) minus `genlayer_node_genvm_permits_current` (13). That metric is free permits, and no capacity metric exists to subtract it from. Fixed: busy now means 0 free permits, or executions or submissions counted during the sample. A validator that is verifiably not selectable passes, with that reason.

Regression tests rebuild this host and check what the guards report now. On her server, if the CLI is on root's PATH, the dry run should now show two lines:

- **epoch:** REFUSE, "epoch 0 passed its minimum length…". This is correct while epoch 0 is overdue.
- **activity:** PASS, "not in the selectable set".

These fixes have not yet been re-run on her server.

### Re-run after the fixes (3 Dec 2026, same server, commit efb1561)

Same command, dry run only. Every guard now gives the right answer: `epoch PASS` (epoch 0; next epoch no earlier than in 153h 22m, read from the chain), `activity PASS` (no GenVM executions and no consensus submissions in 10 s), `baseline PASS` (3 probes). The tool printed the exact inject and rollback commands and ended "DRY RUN: nothing was changed. A live run would be allowed now." No live fault has been injected yet.

## Usage

```
glv-chaos list
glv-chaos show NAME                       # the experiment and its commands, no checks
glv-chaos run NAME                        # dry run (same as: glv-chaos plan NAME)
glv-chaos run NAME --i-understand         # live
          [--override epoch,activity,budget,failover] [--allow-clock-skew]
          [--report FILE.json] [--markdown FILE.md]
glv-chaos status                          # run in progress? last 10 runs
glv-chaos rollback [--pending | --all]    # panic button
glv-chaos render REPORT.json [-o FILE.md]
```

Exit codes:

- `0`: PASS or dry run.
- `1`: FAIL, meaning a finding.
- `2`: ABORTED or ROLLBACK_INCOMPLETE.
- `3`: REFUSED (nothing changed).
- `4`: no such experiment.

Paths and endpoints all have flags: `--install-dir`, `--config`, `--llm-config`, `--ops-url`, `--rpc-url`, `--prom-url`, `--chain-rpc`, `--staking-address`, `--webdriver`, `--state-dir`. The defaults match `install.sh`.

## Reports

Each live run writes `/var/lib/glv-chaos/<run>/report.json` (mode 600) and appends one line to `history.jsonl`. The report contains:

- the experiment and its sha256;
- every guard verdict;
- the exact commands;
- the dead-man unit and when it fires;
- a timeline;
- every probe sample;
- the rollback steps and their results;
- the "clean" check;
- the result: verdict, checks, time to detect and recover, detectors, node downtime, blocks behind, submissions and strike risk.

`render` turns it into Markdown. Two examples from the simulated host are in [`examples/`](examples/):

- `simulated-webdriver-stop`: a FAIL. The watchdog never fires when Docker reports a stopped container as `healthy`, and the harness repairs it at the deadline.
- `simulated-llm-provider-down`: a PASS. Fallback to the second provider, 21 submissions and none failed.

## Tests

```bash
cd tools/chaos && python3 -m pytest        # needs PyYAML; shell tests need root and bash
```

**145 tests, all passing** (Python 3.13, pytest 9, shellcheck 0.11, in a build sandbox as root). There are two layers.

**`tests/test_chaos.py` (139 tests)** runs against `tests/fakehost.py`, a simulated kit host on virtual time:

- **Simulated parts:** Docker restart policy, pause and health; the node unit and transient units; iptables rule lists; tc qdiscs and filters; df and files; clock and NTP; the watchdog and gl-monitor cron jobs; node /health, /metrics and RPC; the staking contract; Prometheus alerts; glv-doctor.
- **Each of the 11 experiments:**
  - the dry run issues no state-changing command and writes nothing;
  - the live run arms the dead-man timer before the first change and disarms it after;
  - its exact inject commands and its rollback commands, in order;
  - after the run, the host is identical to before: iptables, tc, files, LLM config bytes, clock, NTP, container, node and units;
  - the report renders, and holds no secret and no validator address.
- **Findings paths:**
  - watchdog off;
  - Docker reports a stopped container as "healthy";
  - a paused container that the watchdog cannot clear;
  - a single LLM provider, which gives failed submissions and an elevated strike risk;
  - `metrics-port-blocked` is not detected.
- **Every guard:** refuses with no state-changing command; overridable guards work only when named; `standby` and `baseline` cannot be overridden.
- **Time limits and rollback:**
  - the hard limit stops the run, and a rollback step that fails leaves the lock for `rollback --pending`;
  - an abort condition rolls back early;
  - a harness exception and Ctrl-C both roll back;
  - after a simulated `kill -9` (no `finally` runs), the dead-man timer rolls back iptables and the clock, and `rollback --pending` does the same;
  - `rollback --all` sweeps tagged leftovers and leaves other rules alone;
  - a masked node is never started.
- **The command gate:** 24 dangerous commands are refused, and 5 secret paths cannot be read. The genlayer CLI is limited to two read-only commands (4 more refusals).
- **The 3 Dec live dry run (8 tests):**
  - the exact host is rebuilt;
  - the permits reading no longer counts as work;
  - the 403 is retried with the CLI's agent and still fails safe;
  - an RPC that accepts only the CLI's agent works;
  - the CLI fallback gives REFUSE for epoch (overdue) and PASS for activity (not selectable);
  - CLI output the tool cannot parse stays UNKNOWN;
  - not selectable passes even when GenVM is busy;
  - the real `Host` sends the User-Agent and JSON headers.

  Separately, the epoch-info parser has 4 tests.
- **Other:**
  - YAML validation, 11 cases;
  - keccak and ABI decoding;
  - the 429 stub answers 429, binds 127.0.0.1 only, and never logs the Authorization header;
  - every generated `rollback.sh` passes shellcheck.

**`tests/test_shell.py` (6 tests)** runs through the real process boundary:

- **Setup:**
  - the `glv-chaos` bash wrapper;
  - the real `Host` class (subprocess, sockets, signals);
  - mock `systemctl`, `systemd-run`, `iptables`, `docker`, `journalctl`, `ip` and `df` on PATH (`tests/mockbin/`);
  - a local HTTP server that stands in for the node and the chain RPC.
- **What they check:**
  - a dry run;
  - a full live run;
  - SIGTERM to the harness rolls back;
  - `kill -9` of the harness is rolled back by the wrapper's trap;
  - `kill -9` of the whole process group, after which the recorded dead-man `rollback.sh` is executed with bash and rolls back, twice, idempotently;
  - shellcheck of the wrapper and the mocks.

**Not tested:**

- **A live validator.** No real Docker, systemd, iptables, tc, stress-ng or `date -s` was touched. The command output formats in the fakes were written from the tools' documented formats, not captured from a server.
- **A real systemd timer firing.** The dead-man script was executed directly by the test.
- **A real eth_call.** The chain RPC was not reachable from the build sandbox. The epoch reads use the ABI of genlayer-js as bundled in genlayer CLI 0.40.3 and were checked against synthetic replies only.

## Limits and open questions

These are what the first live game day should settle:

- **Node metric names.**
  - `genlayer_node_genvm_permits_current` (free permits, as the Foundation's dashboards use it; a live node exported it),
  - `genlayer_node_genvm_executions_total` (or `_executions`),
  - `genlayer_node_consensus_submit_total{outcome}`.

  These come from the Foundation's monitoring repo, through monitoring-pack. Only the permits metric has been seen on a live node, in the 3 Dec dry run. Whether the counters exist on v0.6.1 is still unconfirmed. If they are missing, the activity guard reports "unknown" and refuses, and votes missed shows "not measured".
- **Selectable as a proxy for duties.** Being in `selectableValidators()` is taken to mean "can be given duties this epoch". Strike risk is a heuristic from the run's own observations. It does not read on-chain strike events. Check `genlayer staking validator-info` after an elevated run.
- **Docker behaviour.** The webdriver experiments exist to find these out:
  - what `.State.Health.Status` shows for a stopped container;
  - whether health checks run while a container is paused;
  - whether `docker restart` (the watchdog) clears a paused container;
  - whether `restart: unless-stopped` restarts a container whose main process was killed from the host.
- **`llm-rate-limited`.** This experiment assumes:
  - GenVM reads the LLM config only at start, so it restarts the node twice;
  - an `openai-compatible` backend accepts `http://127.0.0.1:<port>` as its host.
- **`rpc-slow-link`.** This experiment targets the addresses of the RPC hosts in `config.yaml`. With `provider: conduit` the node may reach the chain through another endpoint. Compare the plan's targets with `ss -tnp | grep genlayernode` before you trust a PASS.
- **`metrics_via_bridge`.** This probe fetches `/metrics` from the docker0 address. That approximates a bridge-network container. It is not the Alloy container itself.
- **`llm-provider-down` and DNS.** This experiment blocks the addresses that DNS returns at injection time. A CDN can hand GenVM other addresses. The `fault-effective` check reports a leak if the provider stays reachable.
- **Scope.** One host only, Linux with systemd, the kit's layout. Experiments never touch the chain, wallets or stake.
