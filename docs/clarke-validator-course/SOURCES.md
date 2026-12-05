# Sources

Every command and flag in this course was checked against one of these, at the version given. `verify.py` repeats the check.

| Source | Version | What it is used for |
|---|---|---|
| GenLayer CLI, `genlayerlabs/genlayer-cli` | tag `v0.40.3`, commit `ed27b718dd8053eb2c4a89545e3d6d84fb5ff705` (27 Nov 2026) | every `genlayer` command and flag; the epoch 0 behaviour of `validator-join`; the labels printed by `validator-info` and `epoch-info`; where keystores live |
| GenLayer docs, `genlayerlabs/genlayer-docs` | commit `a171ba9e26f3210f72cc38c4e4e29db06c4fd519` (5 Dec 2026) | `pages/validators/setup-guide.mdx`, `system-requirements.mdx`, `epoch-zero.mdx`, `monitoring.mdx`: requirements, GenVM setup, Clarke config, keys, `genlayernode` commands, Alloy |
| This kit, `clarke-validator-kit` | the commit this folder lands in | `install.sh`, `scripts/*.sh`, `systemd/genlayer-node.service`, `docker-compose.yaml`, `config/config.clarke.yaml`, `docs/TROUBLESHOOTING.md`, `docs/FAQ.md`, `tools/glv-doctor/glv_doctor.py`, `tools/chaos/README.md` |
| Clarke network dashboard, `yoyoblair333-wq/clarke-network-dashboard` | commit `af34a46` (5 Dec 2026) | `src/pages/guide.html` (the 12-section field guide this course is built on) and `src/app.js` (how `?watch=` matches addresses) |

`sources/cli-v0.40.3.json` is the command table taken from the CLI source (`src/commands/*/index.ts`), and `sources/docs-a171ba9.json` holds the exact lines quoted from the docs. With checkouts at those versions, `python3 verify.py --cli DIR --docs DIR` rebuilds both and confirms they still match.
