# Sources

Every command and flag in this course was checked against one of these, at the version given. `verify.py` repeats the check.

| Source | Version | What it is used for |
|---|---|---|
| GenLayer CLI, `genlayerlabs/genlayer-cli` | tag `v0.40.3`, commit `ed27b718dd8053eb2c4a89545e3d6d84fb5ff705` (27 Nov 2026) | every `genlayer` command and flag; the epoch 0 behaviour of `validator-join`; the labels printed by `validator-info` and `epoch-info`; where keystores live |
| GenLayer docs, `genlayerlabs/genlayer-docs` | commit `a171ba9e26f3210f72cc38c4e4e29db06c4fd519` (5 Dec 2026) | `pages/validators/setup-guide.mdx`, `system-requirements.mdx`, `epoch-zero.mdx`, `monitoring.mdx`: requirements, GenVM setup, Clarke config, keys, `genlayernode` commands, Alloy |
| This kit, `clarke-validator-kit` | the commit this folder lands in | `install.sh`, `scripts/*.sh`, `systemd/genlayer-node.service`, `docker-compose.yaml`, `config/config.clarke.yaml`, `docs/TROUBLESHOOTING.md`, `docs/FAQ.md`, `tools/glv-doctor/glv_doctor.py`, `tools/chaos/README.md` |
| Clarke network dashboard, `yoyoblair333-wq/clarke-network-dashboard` | commit `af34a46` (5 Dec 2026) | `src/pages/guide.html` (the 12-section field guide this course is built on) and `src/app.js` (how `?watch=` matches addresses) |
| patchelf, `NixOS/patchelf` | tag `0.18.0`, commit `99c24238981b7b1084313aca8f5c493bb46f302c` (the version Ubuntu 24.04 ships) | `patchelf.1`: `--print-interpreter` and `--set-interpreter` (module 5, lab drill 1) |
| OpenSSH, `openssh/openssh-portable` | tag `V_9_6_P1`, commit `8241b9c0529228b4b86d88b1a6076fb9f97e4a99` (the version Ubuntu 24.04 ships) | `scp.1`: `-i` and `-r` (module 3 backup) |
| GNU coreutils 9.4 and apt 2.8.4 on Ubuntu 24.04 | `--help` output | `nproc`, `readlink -f`, `stat -c`, `rm -r`, `apt-get remove`: common flags no pinned text above covers |

The `sources/` folder holds what `verify.py` reads: `cli-v0.40.3.json` is the command table taken from the CLI source (`src/commands/*/index.ts`) plus the CLI lines the course quotes; `docs-a171ba9.json`, `dashboard-af34a46.json`, `patchelf-0.18.0.json` and `openssh-9.6p1.json` hold the exact lines quoted, with their line numbers; `local-help.json` holds the five `--help` lines. With checkouts at those versions, `python3 verify.py --cli DIR --docs DIR --dashboard DIR --patchelf DIR --openssh DIR` rebuilds the snapshots and confirms they still match.
