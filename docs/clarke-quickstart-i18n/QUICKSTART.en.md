# Clarke validator quick-start

This guide takes a fresh Ubuntu server to a running GenLayer Clarke validator. It follows the official setup guide at [docs.genlayer.com](https://docs.genlayer.com/validators/setup-guide) and the install script of this kit, [`install.sh`](../../install.sh). Every command below was verified against those sources and is copied from them unchanged.

Versions covered: node `v0.6.1`, GenLayer CLI `0.40.1` or later, Clarke on chain `4221`.

## 1. Before you start

You need a server and a few things on your own computer.

| Resource | Requirement |
|---|---|
| Memory | 16 GB RAM |
| CPU | 8 cores, AMD64 only |
| Disk | 128 GB SSD or NVMe |
| OS | 64-bit Linux (the kit targets Ubuntu 22.04 and 24.04) |
| Software | Docker, Python 3.10 or newer |

The official guide recommends 128 GB of swap. `install.sh` creates 16 GB; add more if your server has the disk for it. Full details are on the [system requirements](https://docs.genlayer.com/validators/system-requirements) page.

A validator uses three addresses:

| Address | What it is | Where it lives |
|---|---|---|
| Owner | Controls the stake: join, deposit, exit, identity | Your own computer, never the server |
| Operator | Signs consensus duties | The node's keystore on the server |
| Validator wallet | A contract created when you join; your on-chain identity | No key; the owner controls it |

Install the GenLayer CLI on your own computer:

```bash
npm install -g genlayer@latest
genlayer --version
```

CLI wallets have no seed phrase. The keystore file plus its password is the only way to recover a wallet, so back up both somewhere other than the server.

## 2. Register the validator

On your own computer, create an owner account and an operator account with `genlayer account create`. Then check the live staking values on Clarke:

```bash
genlayer staking epoch-info --network testnet-clarke
```

Join with the operator you created. The operator must be an account in your local CLI, because the CLI signs a proof of possession with it; an address alone is not enough.

```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

Change `50gen` to the amount you are staking. While Clarke is in epoch 0 the minimum is not enforced, so a smaller join is accepted; the validator is only selected once its self-stake reaches the minimum (42,000 GEN by default). Read [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero) before you stake.

Write down the validator wallet address the command prints, then check it:

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

## 3. Get your API keys

- **Chain RPC key.** The node's WebSocket connection to the chain needs your own key. Create one at [app.conduit.xyz/rpc-keys](https://app.conduit.xyz/rpc-keys). It goes in the environment as `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY`, never in the URLs or in `config.yaml`.
- **LLM key.** GenVM needs at least one LLM provider. The kit's helper saves an OpenRouter key as `OPENROUTERKEY`. See [GenVM configuration](https://docs.genlayer.com/validators/genvm-configuration) for other providers.

## 4. Install the node

On the server, as root:

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

`install.sh` does the following:

- installs Docker, `python3-yaml` and `patchelf`, adds swap and an SSH-only firewall;
- downloads node `v0.6.1` to `/opt/genlayer/v0.6.1`, checks its SHA-256 checksum, and points `/opt/genlayer/current` at it;
- runs the GenVM setup from the real versioned directory, not from the `current` link;
- writes `configs/node/config.yaml` with the Clarke values and downloads the Clarke protocol manifest;
- starts the WebDriver container and installs the `genlayer-node` systemd service.

The kit checks the SHA-256 checksum but not the signature on the checksum file. To check the signature as well, install [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) and run:

```sh
cd /opt/genlayer
export version=v0.6.1 # example target; confirm it is published and approved before use
base=https://storage.googleapis.com/gh-af/genlayer-node/bin/amd64/${version}
wget ${base}/genlayer-node_${version}_SHA256SUMS ${base}/genlayer-node_${version}_SHA256SUMS.sigstore.json
cosign verify-blob \
  --bundle "genlayer-node_${version}_SHA256SUMS.sigstore.json" \
  --certificate-identity-regexp '^https://github\.com/genlayerlabs/genlayer-node/\.github/workflows/release-package\.yml@' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  "genlayer-node_${version}_SHA256SUMS"
```

## 5. Check the Clarke config

`install.sh` writes these values. If you set the node up by hand, they are the lines that make it a Clarke node:

```yaml
rollup:
  genlayerchainrpcurl: https://rpc.testnet-chain.genlayer.com/
  genlayerchainwebsocketurl: wss://rpc.testnet-chain.genlayer.com/
  provider: conduit
consensus:
  consensusaddress: '0xA79dA7c238905fD0F10298cD579B0733ad1B1d0E'
  manifestpath: configs/node/protocol-manifest.json
  chainid: '4221'
  genesis: 713692
node:
  network: clarke
```

- Clarke shares chain `4221` and its RPC URLs with Bradbury. Only `consensus.consensusaddress` and the manifest select Clarke.
- Node `v0.6.1` does not detect Clarke from the address, so set `node.network` to `clarke`. Add it to your existing `node:` section; do not replace the section, because it also holds `node.mode`, `node.validatorWalletAddress` and `node.operatorAddress`.
- The manifest must sit at `configs/node/protocol-manifest.json`. To fetch it by hand, run this from the node directory:

```sh
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
```

## 6. Add secrets and import the operator key

Run these in order. Each prompt hides what you type, and every value goes into `/opt/genlayer/node.env` (mode 600):

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
```

`import-operator.sh` imports the operator keystore you made with the CLI into the node wallet. It asks for the password you gave the operator keystore in the CLI. Copy only the operator keystore to the server; the owner key never goes there.

The official guide also describes a second way: install the encrypted keystore file directly, which keeps the export password out of process arguments. See [Import the Operator Key](https://docs.genlayer.com/validators/setup-guide#import-the-operator-key).

## 7. Run doctor before the first start

`doctor` must run from the install directory with the same environment the node will use:

```bash
cd /opt/genlayer/current
set -a; . /opt/genlayer/node.env; set +a
./bin/genlayernode doctor
```

It checks, in order: the chain connection; the consensus deployment against the protocol manifest at `consensus.manifestpath`; and GenVM (binaries, module config, a live call to each LLM provider, and the WebDriver). Since `v0.6.0` it also checks validator participation and the operator key unlock.

Useful options:

- `doctor --only config` checks the config files without the network.
- `genlayernode doctor fix` runs every repair in one run.
- `doctor --output json` writes one JSON document with a `code` and an `action` for each finding.
- `v0.6.1` adds codes for a stuck sync and late event delivery, such as `NODE_SYNC_STUCK` and `NODE_EVENTS_STALLED`.

Do not start the node until doctor passes.

## 8. Start the node and watch it

```bash
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

The service starts on boot and restarts after a crash. To check on it later:

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

Phone alerts are optional. Install the [ntfy](https://ntfy.sh) app, subscribe to a long random topic name, then run:

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## 9. Health and alerts in v0.6.1

Upgrade to `v0.6.1` if you are on `v0.6.0`. On `v0.6.0`, a provider outage or a full disk makes `/health` return 503. A restart loop driven by that code misses duties and can earn idleness strikes.

In `v0.6.1`:

- `/health` returns 503 only for a stuck sync loop, a stuck event router, or both chain transports down;
- a provider outage, a full disk or a failed submission ledger reports `degraded` with HTTP 200;
- a `disk_filling_up` warning appears when the disk is less than 72 hours from full.

If your alert rules or restart policy read the 503 code, review them. The kit's monitor watches the systemd service and log activity, not `/health`, so it is not affected. The ops port `9153` also serves Prometheus metrics:

```sh
curl -s http://localhost:9153/metrics | grep genlayer_node_
```

See the [changelog](https://docs.genlayer.com/validators/changelog) and [monitoring](https://docs.genlayer.com/validators/monitoring) pages.

## 10. Top 10 fixes

### 10.1 Node exits at once: `genvm interpreter path is stale`

The GenVM setup ran through the `current` link, or before the files reached their final place. Run it again from the real versioned directory:

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

### 10.2 GenVM setup fails: `patchelf is not on PATH`

Ubuntu cloud images do not ship `patchelf`. Run `apt-get install -y patchelf`, then run the setup again as in 10.1.

### 10.3 `GenVM internal error` or `WEBDRIVER_UNAVAILABLE`

The headless browser in the `genlayer-node-webdriver` container hung. Its health check fails, but Docker only restarts a container that exits. Restart it:

```bash
docker restart genlayer-node-webdriver
```

The kit's watchdog does this every 5 minutes.

### 10.4 `401 Unauthorized` from the chain RPC

The node's WebSocket needs your own Conduit key. The CLI works over HTTP without one, which makes this confusing. Check that `rollup.provider` is `conduit`, run `bash /root/setkey.sh`, and restart the node.

### 10.5 Contracts fail and no LLM answers

GenVM needs at least one working LLM provider key. Run `bash /root/setllm.sh`, restart the node, and run doctor again: it calls each provider.

### 10.6 The top-up reached the owner wallet but the stake did not change

Funds in the owner wallet are only a balance. Deposit them into the validator, and keep about 10 GEN in the owner wallet for fees:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```

### 10.7 `validator-deposit` hangs at the password prompt

In some terminals the prompt never accepts input. Read the password from a root-only file so it never appears on screen or in shell history:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

### 10.8 The validator shows `joined`, not `active`

During epoch 0 no validator is selected, whatever its stake. If `validator-info` shows a self-stake at or above the minimum and no ban, you are set. Before the network reaches epoch 2, top up to the minimum, or the validator has no active weight. See [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero).

### 10.9 SSH says `REMOTE HOST IDENTIFICATION HAS CHANGED`

This is expected after you rebuild a server. Remove the old fingerprint and connect again:

```bash
ssh-keygen -R <SERVER_IP>
```

### 10.10 Never run two nodes with the same operator key

Two nodes signing with one operator key is double-signing. Stop the old node before you move the operator to a new server. The kit's [failover design](../../failover/README.md) stops the primary before the standby takes over.

## 11. More help

- [Clarke Validator FAQ](../FAQ.md), [troubleshooting](../TROUBLESHOOTING.md) and the [operations runbook](../OPERATIONS.md) in this kit (English).
- The official [setup guide](https://docs.genlayer.com/validators/setup-guide).
- The terms used in this guide follow GenLayer's [research guide](https://genlayerlabs.github.io/research/); see [GLOSSARY.md](GLOSSARY.md).

If a step here is wrong or out of date, open an issue or a pull request; see [README.md](README.md).
