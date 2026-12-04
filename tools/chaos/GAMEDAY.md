# Game day runbook

A game day is a planned session in which you break your own validator on purpose, one fault at a time, to learn whether it heals before a real outage tests it for you. This runbook covers one operator with one validator (and optionally a failover standby), installed with this kit.

**Budget:** 2 to 3 hours for the first game day. After that, run one experiment per epoch, or a short game day each month and after every node upgrade.

## Before (the day before)

1. **Update the kit.** Run `cd /root/clarke-validator-kit && git pull`.
2. **Check the node is healthy.** Run `sudo python3 tools/glv-doctor/glv_doctor.py`. Fix every FAIL first: the harness refuses to start when the steady state does not already hold.
3. **Check the LLM chain.** Run `tools/llm-chain`'s `lint`, using the README's `systemd-run` line. Write down the try-order. The `llm-*` experiments test exactly that order.
4. **Set the backend.** Open `experiments/llm-provider-down.yaml` and `llm-rate-limited.yaml` and set `params.backend` to the first backend in your try-order.
5. **Dry-run every experiment.** It changes nothing:

   ```bash
   for e in $(glv-chaos list | awk '{print $1}'); do glv-chaos run "$e" | tail -n 1; done
   ```

   Each line says whether a live run would be allowed now and, if not, which guard would refuse.
6. **Check the epoch.** Read the `epoch` guard line. Pick a time well inside the current epoch: the guard needs the next epoch to be at least the hard limit plus 30 minutes away. If the guard says the minimum epoch length has already passed, the next epoch can begin at any block. Wait for the boundary, then come back at least 10 minutes into the new epoch.
7. **Check the standby, if you have one.** Never run experiments **on** the standby (the tool refuses). On the primary, the tool aborts any run before the node has been down long enough for the standby to promote.
8. **Have these open:**
   - your cloud provider's console (power and serial console, in case SSH dies);
   - this runbook;
   - a second SSH session.
9. **Run inside `tmux`.** A dropped SSH session then does not kill the run. If something kills it anyway, the wrapper's trap and the dead-man timer roll back.

## Order of the first game day

Go from "cannot affect consensus" to "can". Stop when any experiment shows **ROLLBACK_INCOMPLETE**, and fix that first.

| # | Experiment | Why at this point |
|---|---|---|
| 1 | `metrics-port-blocked` | Changes nothing the node uses. It proves the inject, rollback and dead-man mechanics on your host. |
| 2 | `webdriver-crash` | The most common real failure. Expect Docker to restart it in seconds. |
| 3 | `webdriver-hang` | The case the watchdog was written for. |
| 4 | `webdriver-stop` | Tells you whether the watchdog sees a stopped container. |
| 5 | `disk-fill-critical` | Checks your alerting. The node keeps running at 9% free. |
| 6 | `llm-provider-down` | Your fallback chain under a real outage. |
| 7 | `rpc-slow-link` | Latency tolerance. |
| 8 | `cpu-saturation` | Needs `apt-get install stress-ng`. |
| 9 | `node-restart` | Takes the node down for real. Usually reports **elevated** strike risk if you are selectable, so it uses up the epoch's budget. |
| 10 | `llm-rate-limited` | Edits the LLM config and restarts the node twice. Next epoch. |
| 11 | `clock-skew` | Last, and only with `--allow-clock-skew`. Next epoch. |

On Clarke, while your validator is not in the selectable set (for example during epoch 0), the strike risk is `none`. That is the cheapest time to run the whole list.

## Running one experiment

```bash
glv-chaos run webdriver-crash                    # dry run: read every guard line
glv-chaos run webdriver-crash --i-understand --markdown /root/chaos-$(date +%F)-webdriver-crash.md
```

While it runs:

- The terminal prints a timeline: dead-man armed, inject, fault visible, detected, rollback, recovered, verify.
- In the second session, watch `journalctl -u genlayer-node -f` and `docker ps`.
- **To stop early, press Ctrl-C.** The harness rolls back, disarms the dead-man timer and still writes the report.

## Verdicts and what to do

| Verdict | Meaning | Do |
|---|---|---|
| **PASS** | The hypothesis held: recovered in time, detected in time where expected, no failed submissions | Note the times in `/root/CHANGELOG` |
| **FAIL** | A finding: the self-healing or alerting did not do what you thought | See "Findings and fixes" below. The host was rolled back and is clean. |
| **ABORTED** | An abort condition (too long down, too far behind, disk too low) or Ctrl-C ended it early | Rolled back. Read `aborted` in the report. |
| **REFUSED** | A guard said no | Nothing changed. Read the guard line. |
| **ROLLBACK_INCOMPLETE** | A rollback step failed or the clean check found leftovers | Run the panic button below **now** |

## Panic button

```bash
glv-chaos rollback --pending     # replays the recorded rollback of the unfinished run
glv-chaos rollback --all         # also removes every glv-chaos iptables rule, unit and fill file
glv-chaos status
```

If the tool itself cannot run, here are the manual equivalents:

| Fault | Undo by hand |
|---|---|
| iptables rules | `iptables -S \| grep glv-chaos` (and `ip6tables -S`), then the same line with `-A` changed to `-D` |
| tc netem | `tc qdisc del dev <interface> root` (the interface is in the report's plan) |
| disk fill | `rm -f /opt/genlayer/glv-chaos-fill-*.bin` |
| clock | `timedatectl set-ntp true`, then `systemctl restart systemd-timesyncd` (or `chronyc makestep`) |
| webdriver | `docker unpause genlayer-node-webdriver; docker start genlayer-node-webdriver` |
| LLM config | `cp -p /var/lib/glv-chaos/<run>/llm-config.bak <path in the report>` then `systemctl restart genlayer-node` |
| stress-ng / stub | `systemctl stop 'glv-chaos-*'` |
| lock | after the above: `rm /var/lib/glv-chaos/ACTIVE` |

The dead-man timer fires on its own at the hard limit plus 60 s. Its log is `/var/lib/glv-chaos/<run>/rollback.log`.

## Findings and fixes

| Finding | Likely fix |
|---|---|
| `webdriver-stop` or `-hang` not recovered by the watchdog | Docker reports a health status the watchdog does not act on. Extend `webdriver-watchdog.sh` to also restart when `.State.Running` is false or `.State.Paused` is true. |
| `webdriver-crash` recovered only by the watchdog, minutes later | The restart policy did not apply. Check `docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' genlayer-node-webdriver`. |
| `llm-provider-down` FAIL with failed submissions | No real fallback across providers. Add a second provider with `tools/llm-chain chain`. |
| `llm-provider-down` `fault-effective` FAIL | The provider is behind a CDN that returned other addresses. Your fallback was not actually tested. Repeat it later. |
| `metrics-port-blocked`: nothing detected | Your monitoring is blind to a scrape path that breaks. Add an alert on the Alloy or Prometheus target's `up`, and see the ufw note in glv-doctor's README. |
| `disk-fill-critical`: no detection within 5 min | Load the monitoring pack's host rules, or schedule `glv-doctor` from cron. |
| `rpc-slow-link` FAIL at 300 ms | The node is sensitive to RPC latency. Pick a closer RPC region or a better plan with your provider. |
| `node-restart` takes longer than your failover threshold | Raise `FAIL_THRESHOLD` on the standby, or expect a failover on every upgrade. |
| `clock-skew` not detected | Turn on NTP monitoring (monitoring pack `HostClockNotSynchronised`). |

## After

1. Render and keep the reports: `glv-chaos render /var/lib/glv-chaos/<run>/report.json -o report.md`.
2. If a run reported **elevated** strike risk, check `genlayer staking validator-info <validator> --network testnet-clarke` in the same epoch. The tool allows only one elevated run per epoch unless you override `budget`.
3. Add one line per experiment to `/root/CHANGELOG`, for example: `2027-01-15 v0.6.1 chaos webdriver-crash PASS ttd 1s ttr 31s`.
4. Fix one finding, then rerun that experiment in a later epoch to confirm the fix.
