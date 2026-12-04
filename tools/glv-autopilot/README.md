# glv-autopilot

**A watchdog for your GenLayer validator that texts you on Telegram when something breaks, explains it in plain English, and fixes it only after you reply YES.** It never runs a command it was not built with, it backs up before it changes a file, every fix has a one-line undo, and it never reads or sends your keys.

> **Status: tested offline only.** 110 tests drive it against a simulated validator host, a fake Telegram server on 127.0.0.1 and stand-in `systemctl`/`docker` programs. It has **not yet run on a live validator or with the real Telegram API**. Start with the dry run below; it changes nothing.

## Why it exists: a silent failure on our own validator

On our Clarke validator the node looked healthy. The service was up, blocks were coming in, nothing was red. But the GenVM LLM config that was active read its API key from a variable called `OPENAIKEY`, and our `node.env` only set `OPENROUTERKEY`. GenVM treats a missing key as an empty one, switches that backend off with a warning, and keeps going. With every backend switched off, the node had no LLM at all, so it would vote Timeout on every transaction that needs one. No alert fired, because nothing had crashed.

We found it by reading the logs, and fixed it by hand in three steps:

```
cp -p genvm-module-llm.yaml genvm-module-llm.yaml.orig-backup      # keep the old config
cp -p genvm-modules-llm-release.yaml genvm-module-llm.yaml          # use the release config, which reads OPENROUTERKEY
systemctl restart genlayer-node
```

The kit's research explains why this trap exists ([docs-vs-code findings F01 and F02](../../research/docs-vs-code/README.md#the-llm-key-trap-in-detail-f01-f02)): the `.env` template lists `OPENROUTERKEY` first, but the default LLM config never reads it. glv-autopilot turns that night of log reading into one Telegram message, and the three commands into one reply.

## What it looks like

![A Telegram conversation: the bot reports the LLM key mismatch with evidence and a proposed fix, the operator replies YES, and the bot confirms the fix and gives the undo command](docs/telegram-incident.svg)

The picture is drawn from the exact messages the code sent in the test scenario of our incident ([`docs/make_chat_svg.py`](docs/make_chat_svg.py) regenerates it). The same conversation as text:

```
bot> PROBLEM clarke-1: LLM backend is switched off (key name mismatch)

     GenVM's LLM config looks for ANTHROPICKEY, GEMINIKEY, HEURISTKEY, OPENAIKEY,
     XAIKEY, but node.env only sets OPENROUTERKEY. With no matching key GenVM turns
     the LLM backend off without stopping the node, so the validator votes Timeout
     on every transaction that needs an LLM.

     Evidence:
     - active LLM config reads: ANTHROPICKEY (anthropic), OPENAIKEY (dev), ...
     - node.env sets (names only): OPENROUTERKEY
     - no enabled backend has a key, so GenVM switches every one off
     - journal: 1 line(s) with "no valid backend detected" in the last 15 min
     - journal: 5 line(s) with "could not detect key for backend" in the last 15 min
     - release config genvm-modules-llm-release.yaml would use: OPENROUTERKEY (openrouter)

     Fix: Use the release LLM config
       (in /opt/genlayer/current/opt/genvm/current/config/)
       1. cp -p genvm-module-llm.yaml genvm-module-llm.yaml.orig-backup
       2. cp -p genvm-modules-llm-release.yaml genvm-module-llm.yaml
       3. systemctl restart genlayer-node
     Undo: sudo glv-autopilot undo K7QH

     Reply YES K7QH to run this (expires 08:15 UTC, in 15 min). Reply NO K7QH to skip.

you> YES K7QH

bot> K7QH: approved. Running: Use the release LLM config ...
bot> K7QH: done and verified. A fresh check 45 s later no longer finds:
     LLM backend is switched off (key name mismatch).
     Undo: sudo glv-autopilot undo K7QH, which runs:
       1. cp -p genvm-module-llm.yaml.orig-backup genvm-module-llm.yaml
       2. systemctl restart genlayer-node
```

## How it works

```
 every 60 s                                   your phone (one chat only)
 ┌──────────────────────────────┐
 │ checks (read-only)           │   problem   ┌──────────────────────────────┐
 │  glv-doctor's 29 checks      │ ──────────▶ │ plain English + evidence     │
 │  + LLM key/config match      │             │ + proposed fix + code K7QH   │
 │  + node log signatures       │             └──────────────┬───────────────┘
 │  + operator gas balance      │                            │ "YES K7QH" within 15 min
 └──────────────────────────────┘                            ▼
                ▲                   ┌────────────────────────────────────────────┐
                │                   │ right chat? right sender? code open, unused,│
                │                   │ not expired, reply newer than the proposal? │
                │                   └──────────────────────┬─────────────────────┘
                │                                          ▼
                │                   ┌────────────────────────────────────────────┐
                │                   │ problem still there? not precompiling?      │
                │                   │ cooldown and daily limit OK?                │
                │                   │ every step on the allowlist?                │
                │                   └──────────────────────┬─────────────────────┘
                │                                          ▼
                │                   backup ─▶ run fixed steps ─▶ check backup hash
                └──── verify: run the checks again ◀───────┘ ─▶ "done and verified" + undo
```

## What it watches

glv-autopilot does not have its own copy of the health checks. It imports [glv-doctor](../glv-doctor/README.md) and runs all 29 of its read-only checks every pass, then adds the ones below. Each alert carries evidence lines saying where the finding came from.

| Problem | How it is detected | Fix it can offer (after YES) |
|---|---|---|
| **LLM key/config mismatch** (the incident) | Reads the active `genvm-module-llm.yaml`, lists each enabled backend's `${ENV[NAME]}`, compares with the key **names** set in `node.env`; adds matching journal lines | `llm-use-release-config`, only if the release config would have a usable key and neither file has a literal key in it |
| OPENAIKEY sent to openrouter.ai (F02) | Enabled `dev` backend reads `OPENAIKEY` and calls openrouter.ai | none; explains the two ways out |
| API key typed into the LLM config | A `key:` that is not an `${ENV[...]}` reference (value never shown) | none; autopilot also refuses to back up or copy that file |
| Node down | glv-doctor `node.running` | `start-node` |
| Node stalled (no log lines for 15 min) | glv-doctor `node.logs` | `restart-node` |
| Crash loop | glv-doctor `node.restarts`, plus any known error signature in the journal | none (a restart does not fix a crash); the evidence says what the log shows |
| Falling behind the chain tip | glv-doctor `node.sync` (warn 5+ blocks, fail 100+) | `restart-node` on fail only |
| Disk nearly full | glv-doctor `host.disk` (warn under 20% free, fail under 10%) | `prune-docker-images` (dangling images only) |
| Clock drift / NTP off | glv-doctor `host.clock` | `enable-ntp` when sync is off |
| Webdriver hung or stopped | glv-doctor `webdriver.health`, journal `WEBDRIVER_UNAVAILABLE` | `restart-webdriver` |
| Secrets file readable by others | glv-doctor `secrets.file` | `env-file-owner-only` (`chmod 600`, file not opened) |
| Firewall blocks monitoring from metrics | glv-doctor `mon.metrics_path` (the kit's ufw incident) | `ufw-allow-docker-metrics` (Docker's private range only) |
| GenVM "interpreter path is stale" | journal signature (TROUBLESHOOTING item 1) | none; points to the fix |
| Chain RPC `401 Unauthorized` | journal signature (TROUBLESHOOTING item 4) | none; points to `setkey.sh` |
| Low operator gas balance | `eth_getBalance` of `node.operatorAddress` on the node's own RPC, against your alert level in GEN | none: **autopilot never moves funds** |
| Anything else glv-doctor flags | its warn/fail result and its own fix text | none |

When the node itself is down, the checks that fail only because of that (RPC, ports, health, metrics, sync) are folded into the one "node down" alert instead of six. While the log shows GenVM precompiling, any fix that would restart the node is put on hold, because a restart would start the precompile over.

You get one message when a problem appears, a repeat only if it gets worse or is still there after 6 hours, and a short "resolved" message when it clears.

## How approval works

1. A problem with a reviewed fix gets a fresh **4-character code** (for example `K7QH`), random, single-use, and valid for **15 minutes** (`approval_ttl_s`).
2. Reply `YES K7QH` to run it or `NO K7QH` to skip it. A bare `YES` works only when exactly one approval is open.
3. Before anything runs, autopilot checks the problem again. If it has gone, nothing runs. It also refuses when the same fix ran in the last 30 minutes or 6 fixes already ran today.
4. It takes the backup, runs the fixed steps one at a time, stops at the first step that fails, and checks the backup's SHA-256 matches the file it replaced.
5. It waits 45 seconds, runs the checks again, and tells you whether the problem is gone, with the undo either way.

Other messages it understands: `status` (check now, and get a fresh code for any fixable problem), `pending` (open approvals), `help`.

## Security model

- **Fixed allowlist, no free-form commands.** Every change is one of 8 fixes written in the source, each a fixed list of argument vectors run without a shell. One gate (`check_argv`) compares every command against that list before it runs. The only variable parts are the backup path (must be `<llm config>.orig-backup` or that plus a timestamp) and, for one undo, a file mode (never world-writable). The tests feed it 26 hostile commands (`rm -rf`, `bash -c`, `cat node.env`, copying `node.env` out, path traversal in the backup name, `ufw disable`, `docker system prune --volumes`, `chmod 777`, `systemctl stop`, `;reboot`, and more) and all are refused. `glv-autopilot fixes` prints the complete list with every undo.
- **Backups and undo.** The LLM fix copies the old config to `genvm-module-llm.yaml.orig-backup` first and never overwrites an existing backup (it adds a timestamp). `sudo glv-autopilot undo <code>` replays the recorded undo through the same gate, refuses if the backup is missing, and runs only once. Fixes that change no file (restarts) need no undo. One fix cannot be undone, and says so: `docker image prune -f` removes only dangling images.
- **One chat, one bot, yours.** It uses your own bot token and talks only to the one `chat_id` you configure. Messages from any other chat, from bots, or (in a group) from users not in `allowed_user_ids` are dropped **without a reply**, so a stranger learns nothing, not even that the bot is alive. They are logged locally as "ignored", without their text.
- **Approvals cannot be replayed.** Codes are single-use and expire. The Telegram update offset is saved **before** a message is handled, so a crash mid-fix never processes it twice. On first start any queued backlog is skipped, so an old "YES" never counts. A reply dated before the proposal, or after its expiry, is refused. Tests cover a server that re-delivers old updates.
- **Secrets are never read or sent.** `node.env` is never opened by autopilot. Key **names** come from two fixed `grep -o` patterns that print only `NAME=`; a test runs the real `grep` on a file with planted keys and checks no value comes back, and another fails if Python ever opens `node.env`. Journal lines are never forwarded, only counts and times of known signatures. Wallet addresses are shortened (`0xcdcd...cdcd`). The bot token lives in a root-only file (refused if group- or world-readable), is kept only in memory and is redacted from every error.
- **No inbound port.** It uses Telegram long polling over HTTPS. Nothing on the server listens for Telegram. Plain `http://` is refused for anything but 127.0.0.1 (the tests).
- **Everything is logged locally.** `/var/lib/glv-autopilot/actions.jsonl` (mode 600) records alerts, proposals, approvals, refusals, each command with its exit code, backups with their hashes, and undo. `glv-autopilot log` shows the tail.
- **Three modes.** `approve` (default), `notify` (alerts only; fixes are shown as commands for you to run), `dry-run` (YES only shows what would have run). `--dry-run` and `--notify-only` on the command line override the config.

## Install (about 5 minutes)

You need the kit on the validator server, root, and Python 3 (Ubuntu 22.04/24.04 ship it). Nothing else to install.

**1. Make a bot.** In Telegram, message [@BotFather](https://t.me/BotFather), send `/newbot`, pick a name. Copy the token it gives you. Then open your new bot and send it `hello`.

**2. Install** (asks for the token with the input hidden; re-running keeps your config and token):

```bash
cd clarke-validator-kit && git pull
sudo bash tools/glv-autopilot/install.sh
```

**3. Tell it your chat:**

```bash
sudo glv-autopilot find-chat
# Chats that messaged your bot (put yours in chat_id):
#   chat_id = 123456789    (private chat, from Sam)
sudo nano /etc/glv-autopilot/glv-autopilot.ini        # set chat_id = 123456789 and label = clarke-1
sudo glv-autopilot test-telegram
```

**4. Dry run.** See exactly what it finds and what it would run. This writes nothing and sends nothing:

```bash
sudo glv-autopilot check
sudo glv-autopilot fixes
```

On the simulated host with our incident, `check` prints the alert above and ends with:

```
With your YES on Telegram, autopilot would run, as root:
  cp -p /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml.orig-backup
  cp -p /opt/genlayer/current/opt/genvm/current/config/genvm-modules-llm-release.yaml /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml
  systemctl restart genlayer-node
To undo, as root:
  cp -p /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml.orig-backup /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml
  systemctl restart genlayer-node
------------------------------------------------------------
Nothing on this server was changed.
```

**5. Start it.** For the first day you can set `mode = dry-run` in the config, so a YES only shows what would run. Then:

```bash
sudo systemctl enable --now glv-autopilot
journalctl -u glv-autopilot -f          # and watch for its "started" message in Telegram
```

To stop: `sudo systemctl disable --now glv-autopilot`. To remove: also delete `/opt/glv-autopilot`, `/etc/glv-autopilot`, `/var/lib/glv-autopilot` and `/etc/systemd/system/glv-autopilot.service`.

### Configuration

All settings are in [`glv-autopilot.ini.example`](glv-autopilot.ini.example), each with a comment. The ones you are most likely to change:

| Setting | Default | What it does |
|---|---|---|
| `[telegram] chat_id` | (required) | The one chat allowed to talk to the bot |
| `[autopilot] mode` | `approve` | `approve`, `notify` or `dry-run` |
| `[autopilot] label` | `validator` | Server name in messages. Do not put an IP here |
| `[autopilot] approval_ttl_s` | `900` | How long a YES code is valid |
| `[checks] min_operator_balance_gen` | `1` | Alert when the operator holds less GEN; `0` turns it off |
| `[checks] ignore` | static items | glv-doctor check ids to leave out (CPU count, version lookup, optional Alloy) |
| `[fixes] enabled` | `all` | `all`, `none`, or a list of fix ids |
| `[node] llm_config`, `llm_release_config` | kit layout | Paths to the active and release LLM configs |

## Tests

```bash
cd tools/glv-autopilot && python3 -m pytest
```

**110 tests, all passing** (Python 3.13, pytest, in a build sandbox). They are fully offline: a socket guard refuses any connection that is not to 127.0.0.1, and a test checks the guard works.

- **Simulated host:** glv-doctor's own test host (`tools/glv-doctor/tests/fakehost.py`, built from the kit's documented command formats), extended with the incident's LLM configs, journal fixtures modelled on the GenVM source strings and the kit's TROUBLESHOOTING log lines, the names-only greps and the operator balance.
- **Fake Telegram:** a small Bot API server on 127.0.0.1 with `getUpdates` offsets and `sendMessage`, which can also misbehave by re-sending old updates.
- **Detection:** the incident with and without a release config, a release config that also lacks a key, literal keys, F02, 12 glv-doctor faults mapped to findings and fixes, node-down folding, journal signatures, precompile hold, balance levels, ignore list.
- **Approval and hostile input:** the full incident flow end to end; YES from another chat, from a group, from a bot, from a user not on the list; replayed approvals and a re-delivering server; backlog before start; replies dated before the proposal or after expiry; wrong codes and junk (`YES ; rm -rf /`, `$(reboot)`, 5,000-character messages); NO; bare YES with one and two approvals open; dry-run and notify modes; disabled fixes; the problem going away before YES; cooldown and daily limit; a failed step; an existing backup; a crash while handling; a Telegram outage.
- **Real files and processes:** the LLM fix and its undo run through the production runner with the real `cp` on a temporary install folder and a stand-in `systemctl`, checking byte-for-byte that the backup matches and the undo restores the original; `install.sh` into a temporary root; the CLI as a separate process.
- **Safety:** 26 hostile commands refused by the gate, 8 refused by the read gate, `node.env` never opened, planted keys and the bot token never in any message, log or state file, state and log files mode 600.

## Limits and what is not verified

- **Not run on a live validator or against the real Telegram API yet.** Telegram behaviour (`getUpdates` offsets, `offset=-1` for the newest update) follows the Bot API documentation; the fake server implements that documentation.
- **The release LLM config.** The fix assumes `genvm-modules-llm-release.yaml` sits next to the active config and reads a key you have set. That is how it was on our Clarke validator, but the node tarball could not be inspected from the build sandbox (suspected item S4 in the docs-vs-code research). Autopilot checks both conditions on your server before it offers the fix, and offers nothing if either fails. Paths are configurable.
- **Log line formats.** "no valid backend detected" and "could not detect key for backend" are strings in GenVM's source and release binary. The other signatures come from the kit's TROUBLESHOOTING notes. Matching is case-insensitive on the phrase only; the surrounding format on node v0.6.x was not captured from a live log.
- **"Not voting" is only seen indirectly**, through sync lag, a silent log and LLM-backend failure. Autopilot does not read on-chain idleness strikes, bans or quarantine; use `genlayer staking validator-info` for those.
- **Operator balance** uses `eth_getBalance` on the node's own RPC (port 9151, `ethereum` endpoint group, which the kit's config enables) and assumes GEN uses 18 decimals. Neither was confirmed on a live node. Set the alert level to whatever margin you are comfortable with.
- **Clock checks** use NTP status only by default. Set `doctor_online = true` to also compare with the chain RPC's clock (one request per pass to the chain RPC).
- **The precompile hold** is a heuristic: a restart fix waits while a precompile line is in the last 15 minutes of the log.
- **The systemd hardening options** in the unit file were not tested under a live systemd. The service runs as root, because the journal, ufw and the fixes need it; what it can change is limited by the allowlist, not by the unit.
- Linux and the kit's layout only (Ubuntu 22.04/24.04, systemd node service). The node-in-Docker layout is detected by glv-doctor, but the fixes assume the systemd service.

## Files

| File | What it is |
|---|---|
| `glv_autopilot.py` | The whole tool: checks, Telegram, approval, fix runner, CLI. Standard library only |
| `glv-autopilot.ini.example` | Config with every setting explained |
| `glv-autopilot.service` | systemd unit |
| `install.sh` | Copies the tool and glv-doctor to `/opt/glv-autopilot`, writes the config and token file, installs the unit (does not start it) |
| `docs/telegram-incident.svg`, `docs/make_chat_svg.py` | The conversation picture and the script that draws it from a real test run |
| `tests/` | Offline test suite, fake Telegram server, fixtures |
