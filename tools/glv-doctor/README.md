# glv-doctor

A read-only health check for a GenLayer validator server. One command prints a pass / warn / fail checklist, and every warning or failure comes with a plain-language fix you can copy.

It is for the moment when something feels off and you do not know where to look, and for the routine check after a restart or an upgrade. It changes nothing on the server.

## What it checks

29 checks, in this order. Thresholds come from the official setup guide (docs.genlayer.com/validators/setup-guide), the monitoring page, and this kit's own scripts.

| Area | Checks |
|---|---|
| Host | 64-bit x86 Linux; 8 CPU cores; 16 GB RAM and how much is free; swap present and not heavily used; disk (warn under 20% free, fail under 10%, warn if the disk is smaller than 128 GB); 15-minute load; Python 3.10+ |
| Docker and node | Docker daemon answers; node running (as the kit's `genlayer-node` systemd service, or as the docs' `genlayer-node` container); restart count; last log line less than 15 minutes old (the journal line itself is not printed) |
| Version | Installed version against the minimum the docs give for Clarke (v0.6.1) and against the newest version tag of `yeagerai/genlayer-node` on Docker Hub, or the one you pass with `--latest` |
| Network | Ports 9151 (RPC), 9153 (health and metrics) and 9155 (admin) are listening; node ports are not open to outside addresses |
| RPC and sync | `eth_chainId` on the local RPC matches `chainid` in `config.yaml`; the public chain RPC is reachable; `gen_syncing` blocks behind (pass under 5, warn 5 to 99, fail from 100, the same bands the Foundation's dashboards use) |
| Clock | NTP sync is on; the clock is within 30 seconds of the chain RPC server's `Date` header |
| Ops endpoints | `/health` returns 200; `/metrics` returns `genlayer_node_` series |
| Webdriver | `genlayer-node-webdriver` exists, is running and is not `unhealthy`; port 4444 is on localhost only; the kit's watchdog cron job is installed |
| Secrets | The env file exists, is not empty and is readable by its owner only; an LLM provider key **name** is set; the RPC key and node password **names** are set |
| Monitoring | The kit's phone-alert cron job and ntfy topic exist; the Alloy container is running; **metrics can get from the node to the monitoring container**; Alloy's web page is not published to the internet |

### The ufw and metrics check

This check exists because of a real incident. The kit turns on ufw with SSH only. The Alloy monitoring container reaches the node's metrics through `host.docker.internal:9153`, which arrives at the host from a Docker address, and ufw drops it. Logs still arrive, because Alloy reads them from a file. Metrics do not. Nothing on the server reports an error.

The doctor reads `ufw status verbose`, looks up the Alloy container's address, and works out whether a rule lets that address reach port 9153, using first-match order as ufw does. If none does, it prints:

```
[FAIL] Metrics reach the monitoring container: ufw blocks the Alloy container from port 9153, so logs arrive but metrics do not
       Fix: Allow Docker's private address range to reach that one port: `sudo ufw allow from 172.16.0.0/12 to any port 9153 proto tcp`. This does not open the port to the internet. Then check the target shows UP at http://localhost:12345/targets, or run this again.
```

If Alloy is not installed yet, the same finding is a warning, so you know before you turn monitoring on.

## Secrets

The doctor never opens `/opt/genlayer/node.env`, keystores, the ntfy topic file or anything with `password` in its name. Its file reader refuses those paths, and a test checks that.

To learn whether an LLM provider is configured it runs `grep -c -E '<pattern>' /opt/genlayer/node.env`. `grep -c` prints a count and nothing else, so no value ever reaches the doctor. The pattern matches lines that set one of the provider variable names from the setup guide (`OPENROUTERKEY`, `ANTHROPICKEY`, `OPENAIKEY`, `GEMINIKEY`, `XAIKEY`, `HEURISTKEY`, `COMPUT3KEY`, `IOINTELLIGENCEKEY`, `MORPHEUS_API_KEY`, `LIBERTAI_API_KEY`, `ATOMAKEY`, `UNHARDCODED_API_KEY`) to a non-empty value. If you would rather it did not touch the file at all, pass `--no-env-scan`; it then only checks that the file exists and who can read it.

The output holds no keys, no wallet addresses and no public IP address, so it can be pasted into a support channel.

"Configured" is not "working". For a live test of the key, the node has its own check, `./bin/genlayernode doctor`, which makes a real call to each provider. glv-doctor prints the exact command.

## Read-only

- It can only run commands from a fixed list: `uname -m`, `docker version|inspect|port|logs`, `systemctl is-active|show`, `journalctl -u`, `timedatectl show`, `ss -H -ltn`, `ufw status verbose`, `grep -c -E`. Any other command is refused before it starts.
- It writes no files and creates no temp files.
- Network: HTTP requests to the node on `127.0.0.1`, one `eth_chainId` call to the chain RPC address in your `config.yaml`, and one request to Docker Hub for version tags. `--offline` skips the last two.

## Install

Nothing to install. It is one Python file that uses only the standard library (Python 3.8+; Ubuntu 22.04 and 24.04 ship newer).

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git   # or: git pull
sudo python3 clarke-validator-kit/tools/glv-doctor/glv_doctor.py
```

To have it as a command:

```bash
sudo install -m 755 clarke-validator-kit/tools/glv-doctor/glv_doctor.py /usr/local/bin/glv-doctor
sudo glv-doctor
```

Run it with `sudo`. Without root it cannot read ufw rules or the journal, and it marks those checks as skipped instead of guessing.

## Usage

```
sudo glv-doctor                    # checklist
sudo glv-doctor --json             # same results as JSON
sudo glv-doctor --offline          # no requests to the internet
sudo glv-doctor --latest v0.6.2    # compare against a version you name
sudo glv-doctor --no-env-scan      # do not let grep count names in the env file
sudo glv-doctor --install-dir /srv/genlayer --config /srv/genlayer/config.yaml --env-file /srv/genlayer/.env
```

Exit code: `0` all passed, `1` warnings only, `2` at least one failure. That makes it usable from cron or CI:

```bash
sudo glv-doctor --json > /root/doctor.json || echo "validator needs attention"
```

## Sample output

This sample was produced by the test suite's simulated host (a kit install with Alloy, a hung webdriver and the SSH-only firewall). It is not from a live validator.

```
glv-doctor 0.1.0 - read-only check of a GenLayer validator host

[PASS] Operating system: Ubuntu 24.04.1 LTS, x86_64
[PASS] CPU cores: 8 cores
[PASS] Memory: 15.3 GB installed, 8.6 GB available
[PASS] Swap: 16 GB swap, 5% used
[PASS] Disk space: 100 GB free of 160 GB (62% free)
[PASS] CPU load: 15-minute load 0.60 on 8 cores
[PASS] Python 3: python3 3.12.3
[PASS] Docker: daemon running, version 27.3.1
[PASS] Node process: running (systemd)
[PASS] Node restarts: 0 restarts since boot
[PASS] Node log activity: last log line 20 seconds ago
[PASS] Node version: v0.6.1 (newest known: v0.6.1)
[PASS] Node ports listening: 9151 RPC, 9153 health and metrics, 9155 admin
[PASS] Ports closed to the internet: node ports are not open to outside addresses
[PASS] Node RPC answers: chain id 4221
[PASS] Chain RPC reachable: rpc.testnet-chain.genlayer.com answered
[PASS] Clock sync: synchronised by NTP; 0 s from the chain RPC server's clock
[PASS] Sync status: 0 blocks behind the chain tip
[PASS] Health endpoint: /health on port 9153 returned 200
[PASS] Metrics endpoint: 4 different genlayer_node_ metrics on port 9153
[FAIL] Webdriver container: container is running but unhealthy (the browser inside has hung)
       Fix: Restart it: `docker restart genlayer-node-webdriver`. Docker does not restart an unhealthy container by itself; the kit's webdriver-watchdog.sh does.
[PASS] Webdriver watchdog: cron job is installed
[PASS] Secrets file: present, owner-only (mode 600)
[PASS] LLM provider configured: 1 provider key name(s) set; the value was not read
[PASS] RPC key and node password set: both names present; the values were not read
[PASS] Phone alerts: monitor cron job and ntfy topic are set
[PASS] Alloy monitoring container: running, health: healthy
[FAIL] Metrics reach the monitoring container: ufw blocks the Alloy container from port 9153, so logs arrive but metrics do not
       Fix: Allow Docker's private address range to reach that one port: `sudo ufw allow from 172.16.0.0/12 to any port 9153 proto tcp`. This does not open the port to the internet. Then check the target shows UP at http://localhost:12345/targets, or run this again.
[PASS] Alloy web page not public: port 12345 is not published to outside addresses

Summary: 27 pass, 0 warn, 2 fail, 0 skipped
Nothing on this server was changed.
```

`--json` gives the same results in this shape (two of the 29 checks shown):

```json
{
  "tool": "glv-doctor",
  "version": "0.1.0",
  "generated_at": "2027-01-15T08:00:00Z",
  "ran_as_root": true,
  "summary": {"pass": 27, "warn": 0, "fail": 2, "skip": 0},
  "exit_code": 2,
  "checks": [
    {"id": "node.sync", "title": "Sync status", "status": "pass",
     "detail": "0 blocks behind the chain tip", "fix": ""},
    {"id": "mon.metrics_path", "title": "Metrics reach the monitoring container", "status": "fail",
     "detail": "ufw blocks the Alloy container from port 9153, so logs arrive but metrics do not",
     "fix": "Allow Docker's private address range to reach that one port: `sudo ufw allow from 172.16.0.0/12 to any port 9153 proto tcp`. ..."}
  ]
}
```

## What was tested, and where

```bash
cd tools/glv-doctor && python3 -m pytest
```

**89 tests, all passing** (Python 3.13, pytest, in a build sandbox on Ubuntu 24.04).

- Most run the real check code against a **simulated host**: a stand-in that answers each command, file and URL from a table. They cover a healthy kit install, each failure listed above, the ufw incident (blocked, fixed, wrong range, DENY before ALLOW, IPv6-only rule, non-root, no Alloy yet, metrics on localhost only), 13 ufw rule formats, version ordering, both output formats and exit codes.
- 2 use the **real** `grep` and a real temporary install folder: one confirms the name count works and returns no values, the other runs the whole script as a separate process and confirms a planted secret appears nowhere in its output and no file in the folder was changed.
- Safety tests: a secret planted in the env file and in Alloy's log never appears in text or JSON output; the env file is never opened by the doctor; 10 state-changing or secret-reading commands (`ufw allow`, `docker restart`, `systemctl restart`, `cat node.env`, and so on) are refused; every command issued in the scenarios is on the read-only list.

**Not tested: a live validator.** The script has been run for real only in the sandbox, which has no node, no Docker daemon, no systemd and no ufw, so there it correctly reports failures and skips. The command output formats in the simulated host were written from the tools' documented formats, not captured from a validator.

## Limits

- **Unconfirmed on a live node:** that the node answers `eth_chainId` on port 9151 (expected, because the kit's config enables the `ethereum` endpoint group; if the port answers but the method does not, the doctor warns instead of failing), and that `/health` returns 200 when healthy and another code when not. `gen_syncing` and its `blocksBehind` field are taken from the official API reference.
- The newest-version lookup reads Docker Hub tags for `yeagerai/genlayer-node`. The docs warn that the newest tag may belong to a different release family than your network. An older installed version is therefore a warning that says to confirm in the release announcement, never a failure.
- The ufw check models plain `ufw status` rules. It does not read raw iptables or nftables rules, `/etc/ufw/after.rules` edits, or a cloud provider's firewall.
- "Ports closed to the internet" cannot see a cloud firewall either, so with ufw off it warns even if your provider already blocks the ports.
- A running webdriver is checked through Docker's health status. The doctor does not load a web page through it.
- It checks the host, not your stake: banned or quarantined status lives on chain. Use `genlayer staking validator-info` for that.
- Clock sync is general server hygiene. The GenLayer docs do not state a clock requirement.
- Linux only. Written for Ubuntu 22.04 and 24.04.
