# Pre-registration: "Your first Clarke validator in an afternoon"

Written and committed before `course-check.sh`, its tests and `verify.py` existed. Anything changed after this commit is listed under "Amendments" at the bottom, with the reason.

## What is frozen here

1. **The eight modules and their time boxes** (240 minutes in all):

   | # | Module | Minutes |
   |---|---|---:|
   | 1 | The four addresses and who holds what | 15 |
   | 2 | Server and firewall | 30 |
   | 3 | CLI and wallets | 25 |
   | 4 | Registration | 25 |
   | 5 | Install with the kit | 40 |
   | 6 | Keys and secrets | 25 |
   | 7 | Start, read the logs, see yourself from outside | 35 |
   | 8 | Self-healing and phone alerts | 45 |

   The break-and-fix lab is extra (about 45 minutes) and optional.

2. **Each module has** a goal, why it matters, steps, one exercise with its expected result, a self-check command with its expected output, and three quiz questions. The answers are in `ANSWERS.md`.

3. **The self-check line.** Every module's self-check ends with
   `sudo bash course-check.sh --module N`, and the expected last line for a finished module is exactly
   `=> Module N: PASS`. A module whose checks include a failure prints `=> Module N: FAIL`; one whose checks could all not run prints `=> Module N: SKIP`.

4. **What `course-check.sh` checks per module** (written down before the script):

   | Module | Its own checks | glv-doctor checks it reuses (by id) |
   |---|---|---|
   | 1 | `config.yaml` names a well-formed validator wallet and operator; they differ; `/root/.gl-validator` matches the config | none |
   | 2 | ufw is active; SSH is allowed | `host.os`, `host.cpu`, `host.ram`, `host.swap`, `host.disk`, `net.exposure` |
   | 3 | `genlayer` is on PATH; its installed version is at least 0.40.1; an operator keystore exists in the CLI folder (a warning if the owner keystore is also on the server) | none |
   | 4 | one chain read (`genlayer staking validator-info --json`): it answers; validator and operator on chain match the config; not banned; self-stake above 0; a warning below 42,000 | none |
   | 5 | `/opt/genlayer/current` points at a real versioned folder; `config.yaml` has `provider: conduit`, chain id 4221, `network: clarke`, `mode: validator`; the protocol manifest exists; the GenVM interpreter path exists; `patchelf` or the musl loader is present; the systemd unit is installed | `node.version` |
   | 6 | the node's keystore folder is not empty; no API key in `config.yaml`; password files under `/root` are mode 600 or stricter; the CLI keystore folder is mode 700 | `secrets.file`, `llm.provider`, `secrets.names` |
   | 7 | the last 300 journal lines hold none of the known failure strings (stale interpreter, missing patchelf, 401, WEBDRIVER_UNAVAILABLE) | `node.running`, `node.logs`, `rpc.local`, `ops.health`, `node.sync`, `ops.metrics` |
   | 8 | the service is enabled and has `Restart=always` | `webdriver.health`, `webdriver.watchdog`, `mon.alerts`, `mon.metrics_path`, `mon.alloy`, `mon.alloy_ui` |

   Where glv-doctor already has a check, `course-check.sh` calls glv-doctor and reads its JSON rather than re-implementing it. For checks the course requires, a glv-doctor warning counts as a failure (`webdriver.watchdog`, `mon.alerts`, `net.exposure`, `secrets.*`, `llm.provider`, `node.running`, `node.logs`, `rpc.local`, `ops.health`, `webdriver.health`); the rest stay warnings.

5. **Read-only rule.** `course-check.sh` never starts, stops, restarts, installs, deletes or edits anything. It never opens `node.env`, a keystore, the ntfy topic file or a password file; it only asks for their size and permissions. Its one write is a temporary `HOME` folder for the single `genlayer` CLI read in module 4 (the CLI creates and chmods `~/.genlayer` on every start); that folder is deleted when the script exits, and `--offline` skips the read.

## Negative controls (decided now)

Run against a fake host (fake `systemctl`, `ufw`, `journalctl`, `genlayer`, a fake glv-doctor, and a fake file tree):

- **Fresh host:** every one of the eight modules must print FAIL.
- **Fully set-up host:** every one of the eight modules must print PASS.
- **Each break drill** in `LAB.md` that changes the server must turn exactly one module from PASS to FAIL, and the matching fix must turn it back:

  | Drill | Expected module to flip |
  |---|---|
  | 1. Stale GenVM interpreter (on a copy of the binary) | 5 |
  | 2. patchelf missing (no musl loader) | 5 |
  | 3. Webdriver stopped | 8 |
  | 4. 401 in the logs (spot-it, no break) | 7, when the log line is present |
  | 7. ufw rule for port 9153 removed (Alloy running) | 8 |
  | 8. Node stopped | 7 |

  Drill 5 (locked owner keystore) and drill 6 (PowerShell quoting) change nothing on the server and flip nothing.

- **Read-only:** after every test run, the fake file tree must be byte-for-byte unchanged and no fake command may have been called with a changing verb (`start`, `stop`, `restart`, `enable`, `disable`, `allow`, `deny`, `delete`, `reset`, `install`, `remove`, `rm`).

## The real-host run (pending)

Blair runs `sudo bash course-check.sh` once on one of her own Clarke validators (about 5 minutes, read-only) and the result is added here as an amendment. Until then the checker is tested only against the fake host.

## What would count as the course failing

- A command in the course that is not in the pinned CLI source, the pinned GenLayer docs or the kit's own scripts (`verify.py` checks this).
- A negative control above that does not behave as stated.
- "An afternoon" is a target, not a measurement. It is only tested when newcomers report their real times.

## Amendments

None yet.
