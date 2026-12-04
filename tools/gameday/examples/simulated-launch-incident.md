# Launch runbook record: NO-GO

> SIMULATED: produced against a simulated host, not a live validator.

| | |
|---|---|
| Run | `20270115T080000Z-launch` |
| Started | 2027-01-15T08:00:00Z |
| Finished | 2027-01-15T08:00:42Z |
| Network | testnet-clarke |
| Pinned version | v0.6.1 |
| Verdict | **NO-GO** |

**Blockers:** `llm.keys_match`, `llm.journal`, `diversity.providers`

## 1. Host hardening

| Status | Check | Detail | At |
|---|---|---|---|
| PASS | Hardware meets the documented minimums | Operating system: Ubuntu 24.04.1 LTS, x86_64; CPU cores: 8 cores; Memory: 15.3 GB installed; Swap: 16 GB swap, 5% used; Disk space: 100 GB free of 160 GB (62% free) | 08:00:01 |
| PASS | SSH: keys only, no password logins | password logins off; PermitRootLogin prohibit-password | 08:00:02 |
| PASS | Firewall on, inbound denied by default | ufw active, default deny incoming | 08:00:02 |
| PASS | Node ports not open to the internet | Ports closed to the internet: node ports are not open to outside addresses; Alloy UI: localhost only | 08:00:03 |
| PASS | Clock synchronised | Clock sync: synchronised by NTP | 08:00:04 |
| PASS | Unattended security updates on | unattended-upgrades enabled | 08:00:05 |
| PASS | SSH brute-force protection | fail2ban active | 08:00:06 |
| CONFIRMED | Out-of-band console works | confirmed by the operator (--confirm) | 08:00:06 |

## 2. Key handling

| Status | Check | Detail | At |
|---|---|---|---|
| PASS | Owner key is not on the validator server | no owner keystore or owner password file found on this server (names checked, contents never opened) | 08:00:07 |
| PASS | Operator keystore installed, owner-only permissions | 1 keystore file(s), owner-only | 08:00:09 |
| PASS | Secrets file is owner-only | Secrets file: present, owner-only (mode 600) | 08:00:10 |
| PASS | Operator and validator wallet set in config.yaml | operator 0xabab...abab, validator wallet 0xcdcd...cdcd | 08:00:10 |
| PASS | No API key inside RPC URLs | 2 endpoint URL(s), none carries a key-like part | 08:00:11 |
| CONFIRMED | Owner key in cold storage | confirmed by the operator (--confirm) | 08:00:12 |
| CONFIRMED | Operator keystore backed up and restore tested | confirmed by the operator (--confirm) | 08:00:13 |
| CONFIRMED | One signer per operator key | confirmed by the operator (--confirm) | 08:00:14 |
| CONFIRMED | Operator rotation rehearsed | confirmed by the operator (--confirm) | 08:00:14 |

## 3. Node install and version pin

| Status | Check | Detail | At |
|---|---|---|---|
| PASS | Running release matches the version you pinned | running v0.6.1 = pin; previous release kept for rollback: v0.6.0 | 08:00:15 |
| PASS | Release tarball matches its published SHA256 | genlayer-node-linux-amd64-v0.6.1.tar.gz matches its SHA256SUMS line | 08:00:16 |
| PASS | Version accepted by glv-doctor | Node version: v0.6.1 (newest known: v0.6.1) | 08:00:17 |
| PASS | node.mode is validator, chain id and manifest set | validator mode, chain id 4221, manifest present | 08:00:18 |
| PASS | Node runs under supervision and starts on boot | Node process: running (systemd); Node restarts: 0 restarts since boot; Node log activity: last log line 20 seconds ago | 08:00:19 |
| PASS | Node is synced with the chain | Node RPC answers: chain id 4221; Chain id matches: 4221; Sync status: 0 blocks behind the chain tip | 08:00:20 |
| PASS | GenVM webdriver healthy, capped and supervised | Webdriver container: running, healthy; Webdriver watchdog: cron job is installed | 08:00:20 |
| CONFIRMED | `genlayernode doctor` passes | confirmed by the operator (--confirm) | 08:00:21 |

## 4. LLM configuration

| Status | Check | Detail | At |
|---|---|---|---|
| FAIL (blocker) | Every enabled LLM backend has its key (the OPENAIKEY/OPENROUTERKEY trap) | no enabled backend has its key set, so GenVM switches every backend off ('no valid backend detected') and the node votes Timeout on LLM transactions; OPENROUTERKEY is set but no enabled backend reads it<br>Fix: Use the release LLM config that reads your key (glv-autopilot offers this fix), or set the variable the active config reads. See research/docs-vs-code F01/F02. A new key in node.env needs a full restart. | 08:00:22 |
| PASS | No API key typed into the LLM config | every key is an ${ENV[...]} reference | 08:00:23 |
| PASS | Keys go where you think (F02) | no OPENAIKEY-to-OpenRouter routing in use | 08:00:24 |
| PASS | glv-llm-chain lint has no failures | every request type (text, json, image-text, image-json) has a candidate | 08:00:25 |
| FAIL (blocker) | No LLM-backend errors in the last 2 hours of the node log | 1 x 'no valid backend detected' (counts only; log lines are not copied)<br>Fix: Match the key names the active config reads with node.env, then restart the node. | 08:00:26 |
| PASS | Web module keeps its SSRF guard | always_allow_hosts is empty (the default) | 08:00:26 |
| CONFIRMED | Provider credit and rate limits known | confirmed by the operator (--confirm) | 08:00:27 |

## 5. Provider diversity

| Status | Check | Detail | At |
|---|---|---|---|
| FAIL (blocker) | At least two usable providers on different hosts | 0 usable backend: no fallback. A 429 storm or an empty balance means Timeout votes<br>Fix: Add a second provider with its own key and credit (`glv_llm_chain.py chain`). | 08:00:28 |
| WARN | Each request type can fall back to another host | request type(s) with one host only: text, json, image-text, image-json<br>Fix: Add a model with the needed supports_json / supports_image flags on another provider. | 08:00:29 |

## 6. Monitoring and alerting

| Status | Check | Detail | At |
|---|---|---|---|
| PASS | Phone alerts configured (down / stalled) | Phone alerts: cron job and topic present | 08:00:30 |
| PASS | /health and /metrics answer | Health endpoint: /health returned 200; Metrics endpoint: 4 genlayer_node_ metrics | 08:00:30 |
| PASS | Metrics reach the monitoring container (the ufw incident) | Metrics reach the monitoring container: a ufw rule allows it; Alloy: running | 08:00:31 |
| PASS | monitoring-pack alert rules loaded | the pack's key alerts are loaded (GenLayerNodeBlocksBehind, HostDiskSpaceCritical, GenLayerConsensusSubmitFailing, WebdriverContainerMissing, GenLayerChainRPCUnreachable) | 08:00:32 |
| PASS | glv-autopilot watching (optional) | glv-autopilot active | 08:00:33 |
| CONFIRMED | A test alert reached a phone today | confirmed by the operator (--confirm) | 08:00:34 |

## 7. Staking and join

| Status | Check | Detail | At |
|---|---|---|---|
| PASS | GenLayer CLI new enough for the current join flow | genlayer CLI 0.40.3 | 08:00:34 |
| PASS | Validator registered; operator on chain matches config | registered; operator 0xabab...abab matches config | 08:00:35 |
| PASS | Not banned or quarantined | not banned | 08:00:36 |
| PASS | Self-stake at or above the deployed minimum | self-stake 42,050 GEN >= minimum 42,000 GEN; epoch 3 | 08:00:37 |
| CONFIRMED | On-chain identity complete | confirmed by the operator (--confirm) | 08:00:38 |
| CONFIRMED | Operator has gas | confirmed by the operator (--confirm) | 08:00:38 |

## 8. Go / no-go

| Status | Check | Detail | At |
|---|---|---|---|
| WARN | A game-day drill was run in the last 14 days | no drill record in /var/lib/glv-gameday from the last 14 days<br>Fix: Run one tabletop before launch: `glv_gameday.py drill run tt-llm-429-storm` (about 20 minutes). | 08:00:40 |
| CONFIRMED | On-call named for the first 48 hours | confirmed by the operator (--confirm) | 08:00:40 |
| CONFIRMED | Rollback known for every change made today | confirmed by the operator (--confirm) | 08:00:41 |
| CONFIRMED | Comms channel and template ready | confirmed by the operator (--confirm) | 08:00:42 |

No keys, no full wallet addresses and no IP addresses are in this record.
