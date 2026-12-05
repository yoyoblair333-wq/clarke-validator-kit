# Your first Clarke validator in an afternoon

A hands-on course for people who have never run a GenLayer node. Eight short modules take you from "what is an operator address?" to a Clarke testnet validator that heals itself and pages your phone. Each module has a goal, the reason it matters, steps, one exercise, a self-check command and a three-question quiz. A break-and-fix lab at the end turns the real failures I hit into drills.

I'm Blair (ForeignRiches Capital). I brought two Clarke validators online in December 2026, and everything here was either run on those servers or checked against the sources in [SOURCES.md](SOURCES.md). The course is built on three things this kit already has: [`install.sh`](../../install.sh) and its scripts, the [troubleshooting page](../TROUBLESHOOTING.md) and the [FAQ](../FAQ.md), plus the dashboard's field guide "Run a GenLayer Clarke validator from zero".

## Who it is for

You can paste commands into a terminal and use SSH, but you have never run a validator. You need an Ubuntu 22.04 or 24.04 server (8 vCPU, 16 GB RAM), about four hours, and some testnet GEN for your owner wallet.

## The modules

| # | Module | Time | You finish with |
|---|---|---:|---|
| 1 | [The four addresses and who holds what](modules/01-addresses.md) | 15 min | an address card, and the rules that stop most early mistakes |
| 2 | [Server and firewall](modules/02-server-and-firewall.md) | 30 min | a server with SSH-key login and an SSH-only firewall |
| 3 | [CLI and wallets](modules/03-cli-and-wallets.md) | 25 min | owner and operator wallets, backed up off the server |
| 4 | [Registration](modules/04-registration.md) | 25 min | a validator wallet on Clarke; epoch 0, the small-stake join and the 42,000 GEN minimum explained |
| 5 | [Install with the kit](modules/05-install-with-the-kit.md) | 40 min | the node installed; the stale GenVM path and patchelf failures understood |
| 6 | [Keys and secrets](modules/06-keys-and-secrets.md) | 25 min | the Conduit RPC key, an LLM key and the node password stored safely; the operator imported |
| 7 | [Start, read the logs, see yourself from outside](modules/07-start-logs-dashboard.md) | 35 min | a running node, a log you can read, your row on the dashboard (`?watch=`), the owner linked in the Portal |
| 8 | [Self-healing and phone alerts](modules/08-self-healing-and-alerts.md) | 45 min | restart on crash, the webdriver watchdog, phone alerts, and metrics reaching monitoring (the port 9153 rule) |
| | [Break-and-fix lab](LAB.md) | 45 min | eight drills, optional |

Quiz answers are in [ANSWERS.md](ANSWERS.md).

**About "an afternoon".** Four hours is a target, not a measurement. I set up my nodes before this course existed, and the time boxes come from that experience, not from a newcomer timing themselves on a fresh server. If you take the course, please open an issue on this repository with your time per module. The first five reports will replace these numbers.

## Checking your progress: `course-check.sh`

```bash
sudo bash docs/clarke-validator-course/course-check.sh              # all eight modules
sudo bash docs/clarke-validator-course/course-check.sh --module 5   # one module
sudo bash docs/clarke-validator-course/course-check.sh --offline    # no chain read (module 4 is skipped)
```

It prints a pass, warn, fail or skip line per check, then `=> Module N: PASS`, `FAIL` or `SKIP`, and exits 0 only if no module fails. With one module, that verdict is the last line; with several, a summary follows. The modules write it as `sudo bash course-check.sh`, meaning you are in `clarke-validator-kit/docs/clarke-validator-course`; from anywhere else, give the full path.

**It changes nothing on your server.** It never starts, stops, installs or edits anything, and it never opens `node.env`, a keystore, a password file or your ntfy topic (it only looks at their size and permissions). Where the kit's read-only [glv-doctor](../../tools/glv-doctor/) already has a check, it runs glv-doctor and reads its JSON instead of repeating the check. Its single write is a temporary `HOME` folder for the one `genlayer` CLI call in module 4, deleted when the script exits, because the CLI creates and changes permissions on `~/.genlayer` every time it starts. `--offline` skips that call. The output shortens addresses and holds no keys or IPs.

| Option | What it does |
|---|---|
| `--module N` | check one module (repeat it, or give `1,4,8`) |
| `--offline` | no chain read; glv-doctor also runs with `--offline` |
| `--install-dir DIR` | the node's install folder (default `/opt/genlayer`) |
| `--no-doctor` | don't run glv-doctor; its checks show as skipped |

Two environment variables exist for the lab and for testing: `COURSE_GENVM_BIN` points the interpreter check at another binary (lab drill 1), and `COURSE_ROOT` makes every host path relative to a fake root (the tests use it).

## Status and limits

- **`course-check.sh` has been tested only against a fake host** (see `tests/`): fake `systemctl`, `ufw`, `journalctl` and `genlayer` programs, a fake glv-doctor and a fake file tree. It has not yet been run on a live validator. The planned real-host run is in [PREREG.md](PREREG.md).
- The negative controls in [PREREG.md](PREREG.md) pass on the fake host: on a fresh host every module fails, on a fully set-up host every module passes, and each lab drill that changes the server flips exactly the module it names.
- The fake glv-doctor in the tests returns what the real one would report for each drill. It is a model of glv-doctor, whose own behaviour is covered by its own tests. One test runs the real `glv_doctor.py` and checks that `course-check.sh` reads its output and that every check id it asks for exists.
- Clarke was in epoch 0 when this was written. When it leaves epoch 0, module 4's notes on joining below the minimum stop applying: you then need `--force` and the validator stays inactive until it reaches the minimum.

## Files

| File | What |
|---|---|
| `modules/` | the eight modules |
| `LAB.md`, `ANSWERS.md` | the lab and the quiz answers |
| `course-check.sh` | the read-only progress check |
| `tests/` | the fake host and the negative-control tests (`python3 tests/test_course_check.py`) |
| `verify.py` | checks every command and flag in the course against the pinned sources, plus the course's structure, and prints `N/N` (`python3 verify.py`, about a minute because it runs the tests) |
| `sources/` | the CLI command table and the lines quoted from the docs, the dashboard, and the patchelf and scp manuals; `local-help.json` holds five `--help` lines recorded on Ubuntu 24.04 for common flags no pinned text covers |
| `PREREG.md`, `SOURCES.md` | what was decided before the checker was written, and the pinned sources |
| `MANIFEST.sha256` | checksums of every file here |
