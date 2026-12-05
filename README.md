# clarke-validator-kit

One-command setup, self-healing and phone alerts for a **GenLayer Clarke testnet validator** on a fresh Ubuntu server.

Built from the scripts used to bring two Clarke validators online on Hetzner Cloud (December 2026), with every fix those setups needed baked in. It turns hours of manual setup and troubleshooting into one command plus four short prompts.

## What it does

| Piece | What it handles |
|---|---|
| `install.sh` | Installs Docker, `python3-yaml` and `patchelf`, adds swap and an SSH-only firewall, downloads the node release and **verifies its SHA256 checksum**, runs the GenVM setup correctly, writes a complete Clarke `config.yaml`, starts the GenVM webdriver container, and installs a systemd service that **auto-starts on boot and restarts on crash**. |
| `scripts/webdriver-watchdog.sh` | Runs every 5 minutes. It restarts the webdriver container if it turns unhealthy or disappears. The headless Chrome inside can hang without the container restarting, which shows up as `WEBDRIVER_UNAVAILABLE` / `GenVM internal error`. |
| `scripts/gl-monitor.sh` | Runs every 5 minutes. It sends a push alert to your phone through [ntfy](https://ntfy.sh) when the node goes **down**, **stalls** (no log output for 15 minutes) or **recovers**, plus one alert when your self-stake reaches 42,000 GEN. |
| `scripts/setkey.sh`, `setllm.sh`, `setnodepass.sh` | Save the Conduit RPC key, the LLM key and the node password into `/opt/genlayer/node.env` (mode 600). Input is hidden and **secrets are never printed**. |
| `scripts/import-operator.sh` | Imports your operator keystore into the node wallet. |

## Before you start

1. You need an Ubuntu 22.04/24.04 server with at least 8 vCPU and 16 GB RAM, logged in as root.
2. Install the [GenLayer CLI](https://docs.genlayer.com), then create an `owner` wallet and an `operator` wallet with `genlayer account create`.
3. Register: `genlayer staking validator-join --operator <OPERATOR> --amount <GEN> --account owner --network testnet-clarke`. Note the **validator wallet** address it prints.
4. Create a Conduit API key at app.conduit.xyz → Nodes, and get an LLM key (for example from OpenRouter).

## Install

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

Then run these in order. Each prompt hides what you type:

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

Phone alerts (optional): install the ntfy app, subscribe to a long random topic name, then run:

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## Check on it

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

## Failover (optional)

`failover/` adds active/standby failover with **fencing**: the standby only takes over after the primary is confirmed stopped, so the operator key never signs from two places. It comes with simulation tests. See [failover/README.md](failover/README.md).

## Tools for running a validator

- [`tools/glv-doctor/`](tools/glv-doctor/): read-only health check (29 checks, including the ufw/metrics incident).
- [`tools/glv-protocol-watch/`](tools/glv-protocol-watch/): **a phone alert when the protocol changes**: any upgrade, admin change, facet swap, address-book change, ownership move, role grant or pause on Bradbury or Clarke, read every 10 minutes by a systemd timer, plus a daily check of every proxy's implementation and admin slot against the deployment book. Read-only, standard library only. The same rules as the dashboard's [Protocol Change Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/protocol-changes.html).
- [`tools/monitoring-pack/`](tools/monitoring-pack/): Prometheus alert rules, Grafana dashboard and runbook.
- [`tools/llm-chain/`](tools/llm-chain/): GenVM LLM fallback-chain linter, chain generator and credit guard.
- [`tools/chaos/`](tools/chaos/): **chaos experiments for your own node**. 11 named faults (webdriver crash, hang and stop; LLM provider down or rate-limited; disk fill; clock skew; metrics port blocked; RPC latency and loss; CPU pressure; node restart). It checks the kit's self-healing and reports time to detect, time to recover, failed submissions and idleness-strike risk. Dry run by default. It refuses near an epoch boundary or while the node is in a round, and rollback is guaranteed by a systemd dead-man timer. See the [game day runbook](tools/chaos/GAMEDAY.md). Tested on a simulated host. On a live Clarke validator it has run only as a read-only dry run.

## Integrations

- [`integrations/glfeeds/`](integrations/glfeeds/): consensus-safe price and weather feeds for Intelligent Contracts, with an example FeedOracle contract (32 tests, genvm-lint passed).

## Intelligent Contracts

- [`contracts/upgrade-sentinel/`](contracts/upgrade-sentinel/): **UpgradeSentinel** reads GitHub release notes, has validators agree on whether an upgrade is security / mandatory / optional (plus deadline and CVEs), and answers `must_upgrade(repo, version)` on chain. Includes a tutorial, 29 tests on real GenLayer CLI releases, and genvm-lint.
- [`contracts/release-attest/`](contracts/release-attest/): **ReleaseAttest** has validators attest GenLayer node and GenVM releases: publish time, SHA-256 of the artifacts (checksum file, downloads, GitHub digests), the Docker image digest, and breaking changes and operator actions quoted verbatim from the notes. Outages give `unknown`, never `false`. 60 tests on real captured payloads, with a live studionet run on node v0.6.1, v0.6.0 and v0.5.14 and GenVM v0.3.0-rc7.

## Research

- [`research/greyboxing/`](research/greyboxing/): audit of GenVM's stock LLM-module script (6 gaps, incl. prompt-section breakout) and a drop-in greyboxing layer with 16 tests.
- [`research/adversarial/recallwatch/`](research/adversarial/recallwatch/): adversarial test pack (16 attacks, 7 findings with fixes) against the RecallWatch Intelligent Contract.
- [`research/benchmarks/`](research/benchmarks/): benchmarks for greyboxing effectiveness, contract cost profiles and RecallWatch accuracy.
- [`research/fee-simulator/`](research/fee-simulator/): replication of the Labs fee-distribution simulator test suite.
- [`research/gas-simulator-testnet/`](research/gas-simulator-testnet/): the fee simulator checked against **236 real testnet settlements**, address by address: 233 exact matches (all appeals and burns included), plus two findings (leader fee in all-idle rounds, rotation payouts) and the undocumented fee-event ABIs.
- [`research/three-deployments/`](research/three-deployments/): field survey of chain 4221's **three GenLayer deployments** (Clarke, Bradbury and an unnamed third holding 98% of the stake): economics, epoch timing, registries, the d3 quarantine contradiction and shared operators.
- [`research/bradbury-consensus/`](research/bradbury-consensus/): **238 settled Bradbury transactions** analysed: validator selection fits √stake rather than stake (χ² test), timeout concentration, finality latency, traffic and appeals.
- [`research/wizard-of-coin/`](research/wizard-of-coin/): AI-security case study of **4,423 attacks** on the Wizard of Coin contract: how the one win worked, why the named-model validators never voted, and fixes.
- [`research/studio-validators/`](research/studio-validators/): **what Studio's validators actually do**: 'idle' votes are validators cancelled once the outcome is fixed (confirmed in Studio source), so dissent is never recorded; the explorer shows models only on cancelled votes; all 20 validators can fall back to the same model; leader-only testing of private Wizard copies.
- [`research/studio-ecosystem/`](research/studio-ecosystem/): **census and static security audit of all 9,366 Studio Next contracts** (3,754 unique sources): equivalence-principle usage vs outcomes, 481 prompt-injectable contracts, 888 with caller-chosen evidence URLs, rubber-stamp validators, and the Wizard of Coin's break-fix-break history (a pre-launch build lost the coin 12 times).
- [`research/full-history/`](research/full-history/): **every consensus event on chain 4221** (738,244 events, 60,440 transactions): on-chain weight parameters per deployment, selection-exponent fit on 12,520 seats, uniform leader choice, a post-mortem of the retired deployment (two contracts caused 99% of 77,174 leader timeouts), appeal behaviour, and a docs-vs-chain scorecard.
- [`research/stake-economics/`](research/stake-economics/): **GenLayer's economic model verified on chain**: rewards = flat share + √(stake two epochs back) to within 0.3%, slashing = documented 1% split 80/20 as rates, bans and delays as documented; plus what the docs don't say: 69% of Bradbury stake is inflation, an early ban cost 220× its fine, splitting stake pays 1.5–1.8×, and a falsifiable slash prediction.
- [`research/vote-independence/`](research/vote-independence/): **do validators vote independently?** 133,000 votes: dissent clusters by transaction (38% conditional rate vs 1–2% base), 178 decisions were settled by one vote, validators differ sharply in strictness (p ≈ 10⁻¹²), and two validator pairs vote alike or opposite beyond what their strictness explains.
- [`research/timeout-economics/`](research/timeout-economics/): **what a timeout storm costs**: on the retired deployment, 28,260 failing transactions used 80% of leader activations and were refunded in full; leaders got about 95 fee units per wasted attempt.
- [`research/appeal-economics/`](research/appeal-economics/): **appeal economics verified**: 2.5× payout exact in 365 of 365 successful appeals, failed bonds shared among majority-aligned appeal validators (206 of 207), bond = per-validator rate × committee size, original committee usually unpaid after an overturn, and appellant funding covering the re-vote.
- [`research/fee-split/`](research/fee-split/): **the 85/10/5 fee split checked payout by payout** on all 4,987 Bradbury transactions that paid validators: the rounding rule is exact in 99.4%, appeal bonds carry no overlay, and fees are negligible next to inflation.
- [`research/validator-reliability/`](research/validator-reliability/): **a fair reliability score**: timeouts minus what round-mates' behaviour predicts; five Bradbury validators stand out, three of them repeat cases from the retired deployment, while most operators' problems don't carry over.
- [`research/staking-events/`](research/staking-events/): **catalogue of 39 staking events missing from the SDK's staking ABI,** with evidence for what several record: facet setup, the per-epoch inflation pot, slash codes and the caller reward, the epoch recorded at join and a per-epoch validator count.
- [`research/idleness-bans/`](research/idleness-bans/): **230 idleness bans checked against the three-strike rule** using the on-chain strike event: every Bradbury ban fired on exactly the third strike, 147 of 149 first bans on the retired deployment did, and each strike is one 0.8% slash.
- [`research/consensus-timing/`](research/consensus-timing/): **consensus timed on 4,678 Bradbury transactions:** 17 seconds median to acceptance, a 30-minute appeal window, and committees with outside validators taking twice as long as all-Labs ones.
- [`research/appeal-window/`](research/appeal-window/): **what an appeal does to finality time:** in 29 upheld appeals the window paused for the vote and was neither restarted nor shortened by more than a few seconds.
- [`research/chain-census/`](research/chain-census/): **a census of GenLayer contracts on chain 4221:** 17 staking contracts and 8 consensus contracts with transactions, ten sharing Bradbury's owner, including two large ones no public document names.
- [`research/three-strikes/`](research/three-strikes/): **the three-strike ban rule tested on four deployments:** 441 of 441 first bans fall on exactly the third strike, once strikes are counted by the epoch they land in.
- [`research/slash-enforcement/`](research/slash-enforcement/): **who enforces a slash:** every applied slash on two deployments was sent by the validator's own registering address, two epochs late as documented; no third party ever applied one, and a simulation shows 116 slashes (1.07M GEN from validators, 6.50M from delegators) still pending on the retired deployment.
- [`research/speed-vs-dissent/`](research/speed-vs-dissent/): **does it pay to check:** dissenting votes commit later than agreeing ones on two deployments (44 of 49 validators are slower when they dissent), in 50 single-round transactions every minority dissenter went unpaid (42% of all disagree votes are minority votes), and a validator that agreed 806 times out of 806 was never penalized for it.
- [`research/upgrade-keys/`](research/upgrade-keys/): **who can change the rules:** all 30 staking, consensus and strike contracts found on chain 4221 are upgradeable transparent proxies; for 23 the upgrade authority is an address with no contract code and no on-chain delay, one address holds it for 13 including Bradbury and Clarke staking, and the deployer addresses still hold an unnamed role on all 17 staking contracts.
- [`research/committee-capture/`](research/committee-capture/): **committee majorities under √stake selection:** a sampling model, checked against on-chain seat counts, of how often an entrant who splits stake across minimum-size validators would hold a majority of a 5-seat committee (5.3% of draws at 10% of stake, against 0.8% under linear weighting). A model of selection, not an observed attack.
- [`research/canary-transactions/`](research/canary-transactions/): **testing whether validators check:** a specification for canary transactions (rounds where the leader's result is wrong on purpose) and a model of how many are needed: 60 per epoch would flag an always-agree validator within three epochs with probability 99.8%; 6 per epoch gives 7.5%. A proposal and a model; no canary has been run.
- [`research/validator-earnings/`](research/validator-earnings/): **how the validator reward pool is divided:** at Bradbury's epoch 10, 47 validators shared 883,365 GEN with a Gini of 0.116 among earners (0.303 cumulatively, because the seven launch validators earned alone in the first two reward epochs), and a static reweighting shows the square-root rule and the equal per-validator part doing the flattening.
- [`research/validator-accuracy/`](research/validator-accuracy/): what **five-seat vote splits** can and cannot say about validator agreement and committee size: latent-class fits to 4,731 Bradbury and 19,108 retired-deployment rounds (no per-validator ratings; classes are model-inferred and the simplest model is rejected), with committee-size and two-disagree-threshold scenarios to 13 seats and the limits stated.
- [`research/quantum-exposure/`](research/quantum-exposure/): **quantum exposure census:** on Bradbury all 9,376,830 GEN of self-stake is controlled by 39 owner addresses whose public keys are inferred to be recoverable from chain data (not a present-day vulnerability), 48 of 49 operator addresses and the shared upgrade address have signed too, and a 9-item migration hypothesis builds on what GenLayer already does well (separate owner and operator keys, contract wallets), with ML-DSA-44 signatures 37 times today's size.
- [`research/formal-model/`](research/formal-model/): **Optimistic Democracy as a checked TLA+ state machine:** 16 safety properties hold over 30.9 million states (a finalized result never changes, no appeal after finality, fresh appeal committees, no deadlock); 7 counterexamples, incl. leader-timeout appeals that leave even or one-member committees (three 4-validator rounds on Bradbury); 520 of 521 Studio and 4,932 of 4,935 Bradbury transactions replay through the model.

## Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for the real errors hit during setup and how the kit fixes each one, and the **[Clarke Validator FAQ](docs/FAQ.md)** for the questions new operators keep asking (staking, activation in epoch 0, wallets, alerts, portal linking).

## Security notes

- No keys or passwords live in this repo. Every secret goes into `/opt/genlayer/node.env` (root-only, mode 600).
- Node RPC/ops ports are not opened in the firewall, and the webdriver binds to `127.0.0.1` only.
- Back up `/root/.genlayer/keystores/` and your passwords off the server. CLI wallets have **no seed phrase**: the keystore file plus its password is the only way to recover a wallet.

## License

MIT
