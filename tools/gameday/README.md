# glv-gameday: mainnet launch runbook and game-day kit

**Launch day is when a validator operator has the most to coordinate and the least practice. glv-gameday turns it into an executable checklist: one command walks eight go/no-go gates (host, keys, version pin, LLM config, provider diversity, monitoring, staking, people), runs only read-only checks, asks you to confirm what a machine cannot see, and records every result with a timestamp and a GO / GO WITH RISKS / NO-GO verdict. When something breaks later, eight incident playbooks share one severity scale and one shape (detection signals, first 5 minutes, mitigation, rollback, comms template). And because a playbook nobody has rehearsed is a guess, it ships 17 scored drills: 8 tabletop scenarios that change nothing, and 9 technical drills that run this kit's glv-chaos experiments (dry run unless you say `--live`), each scored on time to detect and time to mitigate, with an after-action report drafted for you.**

It is an orchestrator. The checks themselves come from tools this kit already has ([glv-doctor](../glv-doctor/README.md), [glv-llm-chain](../llm-chain/README.md), [glv-chaos](../chaos/README.md)); glv-gameday decides what launch needs, in what order, and what counts as ready.

> **Status: tested offline only.** 147 tests drive it against simulated validator hosts and simulated glv-chaos runs, with network connections and real processes blocked during the tests. It has **not yet run on a live validator**. One smoke run on a non-validator Linux box (no node installed, `--offline`) completed without errors and reported NO-GO, as it should. See "Limits".

## How to use it in 5 minutes

No server needed for a first look: the `--sim` flag runs everything against the test fixture.

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git && cd clarke-validator-kit
G="python3 tools/gameday/glv_gameday.py"

$G gates                                                      # the 8 gates and 50 checks
$G --sim tools/gameday/tests/fixtures/healthy.json --no-record launch --pin v0.6.1
$G playbooks                                                  # the 8 incident playbooks
$G drill list                                                 # 8 tabletop + 9 technical drills
$G --sim tools/gameday/tests/fixtures/healthy.json --no-record drill run tt-llm-429-storm
```

On your validator, as root (Python 3 standard library; PyYAML, which the kit installs, to read YAML):

```bash
sudo $G launch --network <network name> --pin <announced version>     # read-only; expect NO-GO the first time
sudo $G launch --network <network name> --pin <announced version> --interactive   # answer the confirmations
sudo $G drill run tt-key-compromise --team "you, your backup"          # 20-minute tabletop, scored
sudo $G drill run tech-webdriver-crash                                  # glv-chaos dry run: changes nothing
```

Records go to `/var/lib/glv-gameday/` (mode 600): `<time>-launch.json` and `.md` for each walk, `drill-<time>-<id>.json` and `.aar.md` for each drill. Exit codes: 0 GO, 1 GO WITH RISKS, 2 NO-GO. Use `--confirm id,id` or `--confirm-file` in scripts.

The full timeline (T-7 days to the first epoch) is in [RUNBOOK.md](RUNBOOK.md). Drill mechanics and scoring are in [DRILLS.md](DRILLS.md).

## What it looks like

A simulated host with the LLM key trap this kit's own operators hit (the active config reads `OPENAIKEY`, `node.env` sets only `OPENROUTERKEY`). Every other gate is green; the launch is still stopped:

```
4. LLM configuration
  [FAIL]      Every enabled LLM backend has its key (the OPENAIKEY/OPENROUTERKEY trap): no enabled backend has its
              key set, so GenVM switches every backend off ('no valid backend detected') and the node votes Timeout
              on LLM transactions; OPENROUTERKEY is set but no enabled backend reads it
              Fix: Use the release LLM config that reads your key (glv-autopilot offers this fix), or set the
              variable the active config reads. See research/docs-vs-code F01/F02. ...
  [FAIL]      No LLM-backend errors in the last 2 hours of the node log: 1 x 'no valid backend detected'
              (counts only; log lines are not copied)
...
Verdict: NO-GO  (blockers: llm.keys_match, llm.journal, diversity.providers)
```

Full output, JSON record and Markdown record: [examples/](examples/) (all marked SIMULATED; `examples/make_examples.py` regenerates them). A scored tabletop and its after-action draft are there too.

## What's inside

| Path | What it is |
|---|---|
| `glv_gameday.py` | The tool: `gates`, `launch`, `playbooks`, `playbook`, `drill list/show/run/score`, `aar` |
| [RUNBOOK.md](RUNBOOK.md) | Launch-day timeline: T-7 days, T-3, T-1, T-2 hours, T-0, T+1 hour, first epoch |
| [playbooks/](playbooks/README.md) | Severity scale (SEV1 to SEV4 with acknowledge and update times) and 8 playbooks: LLM outage / 429 storm, GenVM web-render abuse (high level only), falling behind and idleness strikes, key compromise, disk / memory exhaustion, bad upgrade, RPC outage, stuck appeal |
| [DRILLS.md](DRILLS.md) | How to run tabletop and technical drills, the scoring scale, and a sustainable rhythm |
| `drills/tabletop/*.json` | 8 scenarios: timed injects, facilitator questions, targets, expected actions, debrief questions |
| `drills/technical.json` | 9 drills, each bound to one glv-chaos experiment and one playbook |
| `templates/` | After-action report (blameless) and comms templates (first update, follow-up, resolved, planned maintenance) |
| `tests/` | 147 offline tests and the simulated-host fixture |

### The eight gates

| Gate | Automatic, read-only | You confirm |
|---|---|---|
| 1. Host hardening | glv-doctor host, clock and exposure checks; `sshd -T` (no password logins); ufw active with default deny; unattended upgrades; fail2ban | console access, cloud 2FA |
| 2. Key handling | **owner keystore or owner password file on the server is a blocker** (file names only); operator keystore modes; secrets file mode; config addresses; no key embedded in an RPC URL | owner key cold; operator backup and restore tested; one signer per operator key; rotation rehearsed with [glv-rotate](../glv-rotate/README.md) `plan` |
| 3. Node and version pin | release link against `--pin`; tarball re-hashed against its SHA256SUMS line; glv-doctor version, process, restarts, sync; webdriver memory cap and restart policy; `node.mode: validator`, chain id, manifest | `genlayernode doctor` passes |
| 4. LLM configuration | key **names** against what the active config reads (F01/F02 trap); `OPENAIKEY` sent to openrouter.ai (F02); literal keys; glv-llm-chain lint; journal signature counts; web module `always_allow_hosts` empty | provider credit and rate-limit tier |
| 5. Provider diversity | at least two usable providers on different hosts; every request type (text, JSON, image-text, image-JSON) can fall back to another host | |
| 6. Monitoring | phone alerts, `/health`, `/metrics`, the ufw metrics-path incident (from glv-doctor); monitoring-pack rules loaded in Prometheus; glv-autopilot running (optional) | a test alert reached a phone today |
| 7. Staking and join | genlayer CLI at least 0.40.1 (docs); `validator-info --json`: operator matches config, not banned or quarantined, self-stake against the minimum from `epoch-info` (epoch 0 is a warning, per the docs) | identity complete; operator gas |
| 8. Go / no-go | a drill record in the last 14 days | on-call named; rollback known; comms ready |

Staking steps follow the GenLayer docs as checked in a local clone of `genlayer-docs` (commit `264e880`, 26 Nov 2026): the owner / operator / validator-wallet split, the wizard and vesting paths, the deployed minimum read from `epoch-info` ("42,000 GEN is a protocol default, not a guaranteed current network setting"), and the epoch-0 rules.

## How this differs from existing kit work

glv-gameday adds three things the kit did not have: **a launch go/no-go with a timestamped record, a common incident-response layer (severity scale, playbooks, comms), and drills that are scored and end in an after-action report.** It deliberately re-implements none of the checks and none of the faults.

| Existing piece | What it does | What glv-gameday adds on top, and the overlap |
|---|---|---|
| [glv-doctor](../glv-doctor/README.md) | 29 read-only health checks of a running host, right now | glv-gameday **calls** it (`--json`) and folds its results into gates; its fix text is passed through unchanged. The other ~25 automatic checks (SSH, firewall policy, owner key on host, version pin, checksum, LLM key names vs config, provider diversity, Prometheus rules, staking state), the 13 confirmations and the verdict are new. **Overlap:** gate rows built from doctor results say the same thing doctor says, by design. |
| [glv-autopilot](../glv-autopilot/README.md) | Watches continuously and fixes after a Telegram YES | Nothing in glv-gameday watches or fixes. The F01/F02 key check overlaps with autopilot's detector in purpose (catching the trap **before** launch vs **while running**); the code is separate and reads key names with the same names-only grep. |
| [glv-chaos](../chaos/README.md) and its [GAMEDAY.md](../chaos/GAMEDAY.md) | Injects one fault with guards and measures recovery; GAMEDAY.md is the procedure for running those experiments | glv-gameday **calls** glv-chaos for technical drills and scores its report on the same scale as tabletops. Tabletop scenarios (key compromise, stuck appeal, bad upgrade, web-render abuse) cover incidents that cannot be injected safely. **Overlap:** the word "game day"; read chaos's GAMEDAY.md before a live run, it remains the authority on experiment order and the panic button. |
| [monitoring-pack](../monitoring-pack/README.md) RUNBOOK | One paragraph per alert: what it means | Playbooks are per **incident**, not per alert: they name the alerts that signal it, then add severity, first 5 minutes, rollback and comms. Gate 6 checks the pack's rules are loaded. |
| [docs/OPERATIONS.md](../../docs/OPERATIONS.md) | Day-2 procedures and a six-row incident table | Playbooks link to its upgrade, rotation and resource procedures instead of copying them. **Overlap:** its incident table and the playbooks cover some of the same symptoms; the playbooks are the longer form. |
| [glv-rotate](../glv-rotate/README.md) | The operator-rotation wizard | The key-compromise playbook and tabletop route to it; gate 2 asks you to have run `plan` once. |

## Safety and secrets

- **Read-only.** Every command goes through one allowlist: `systemctl is-active|is-enabled|show`, `docker inspect|ps`, `ufw status verbose`, `sshd -T`, `journalctl -u`, `genlayer --version` and `genlayer staking validator-info|epoch-info`, `sha256sum` of a release tarball, the two names-only greps, and `python3` of glv-doctor or glv-chaos only. The tests check 18 hostile or malformed commands against it (`systemctl restart`, `docker rm`, `ufw disable`, `genlayer staking validator-exit`, `cat node.env`, other grep patterns, other scripts...). HTTP goes only to `127.0.0.1`. The only files it writes are its own records.
- **Never reads a secret.** It refuses to open `node.env`, any keystore, any file with "passw" in its name, the ntfy topic, `~/.ssh`, the failover env and the autopilot token. Key names come from `grep -o` patterns that print only `NAME=`. Owner-key detection lists file **names**. Journal lines are counted, never copied. A test plants fake keys and passwords in the simulated host and checks none reaches the output or the records.
- **Redacted output.** Wallet addresses are shortened (`0xabab...abab`), public IPs and token-like strings are replaced, so records can go into a support channel.
- **Drills inject nothing themselves.** Tabletops are talk. Technical drills call glv-chaos, which stays a dry run unless you pass `--live`, and even then applies its own guards (epoch, activity, standby, budget), dead-man timer and rollback.

## Limits

- **Not run on a live validator yet.** The command outputs it parses (`sshd -T`, `ufw status verbose`, `validator-info --json`, `epoch-info`) follow their documented formats and the shapes this kit's other tools already parse; `validator-info --json` field names (`operator`, `banned`, `vStake`) come from glv-rotate's CLI model, not from a live mainnet node.
- **Mainnet specifics are inputs, not knowledge.** The network name, pinned version and minimum stake come from you (`--network`, `--pin`, `--min-stake`) or from `epoch-info`. The default network is `testnet-clarke`, because that is what this kit runs today.
- **`epoch-info` minimum stake** is read only if its output has a "min ... stake" line; otherwise the check asks for `--min-stake` instead of assuming 42,000.
- **Kit layout assumed** for default paths (`/opt/genlayer/current`, systemd `genlayer-node`, `/root/.genlayer/keystores`); every path is a flag. The docker-compose node layout is detected by glv-doctor, but the version-pin and keystore checks assume the kit's release folders.
- **Confirmations are self-reported.** The tool records who-said-what-when; it cannot prove a backup exists.
- **Scores compare a team with itself.** Tabletop timing is scenario time, so it measures decisions, not typing speed.
- **The web-render playbook is high level on purpose.** It covers detection, containment and reporting, not how such load is produced.

## Tests

```bash
cd tools/gameday && python3 -m pytest
```

147 tests, under one second, no network and no real processes (both are blocked by the test fixture). They cover: every gate against healthy and broken simulated hosts (the F01/F02 incident, F02 routing, literal keys, single provider, single gateway, owner key on host, loose keystore modes, password SSH, firewall off, key in an RPC URL, pin mismatch, tampered tarball, wrong node mode, missing webdriver cap, ban, operator mismatch, low stake in and after epoch 0, no doctor, offline); verdict rules and confirmations (flags, file, interactive); records and timestamps; secret and address non-leakage; the command allowlist and secret-path refusals; the tabletop engine with a fake clock; glv-chaos dry and live hand-off; scoring curves; after-action rendering; playbook structure, links and cross-references.
