# glv-rotate

A step-by-step wizard for rotating a GenLayer validator's **operator key**: the hot key the node signs with. It runs on the node server, checks that the moment is safe, prints every command before it runs it, asks before each change, and knows how to undo each step that can be undone.

> **Status: tested only against a fake host.** glv-rotate has **not been run on a live validator**. The 58 tests drive it against fake `genlayer`, `systemctl`, `journalctl`, `pgrep`, `docker` and `genlayernode` programs and a fake chain RPC. Read the plan output (`glv-rotate plan`) before you trust it with a real node, and read "What is not verified" below.

## Why a wizard

Rotating the operator touches three things that must stay in step: the validator wallet on chain, the node's keystore, and `operatorAddress` in `config.yaml`. Do them in the wrong order and the node either signs with a key the chain no longer accepts (missed duties) or, if a second copy of the old setup is running somewhere, two machines sign for one validator. The docs are blunt about the second case: "Never run both nodes with the same operator simultaneously."

Since genlayer CLI 0.40.3 the rotation is also two on-chain steps, not one: the owner **initiates** a transfer with a possession proof signed by the new key, then the owner (or the new operator) **completes** it once the wallet's operator-transfer delay has passed.

## Install and run

```bash
# on the node server, as root; Python 3 standard library only
install -m 755 tools/glv-rotate/glv_rotate.py /usr/local/bin/glv-rotate

# 1. create the new operator in the CLI (or let glv-rotate do it with --create-operator)
# 2. look before you leap: preflight + every command, nothing changes
sudo glv-rotate plan --new-operator-account operator-2 \
  --owner-password-file /root/owner-password.txt \
  --new-operator-password-file /root/operator-2-password.txt \
  --node-password-file /root/node-password.txt
# 3. the real thing; every change asks first
sudo glv-rotate run ...         # same options as plan
# later
sudo glv-rotate verify     # re-check the chain, the node and the signing evidence
sudo glv-rotate status     # what has been done so far
sudo glv-rotate rollback   # undo the host-side steps of an unfinished rotation
```

Password files must be owned by the user running glv-rotate and not readable by anyone else (`chmod 600`). Leave a `--*-password-file` option out and glv-rotate asks for that password at a hidden prompt instead. All passwords are collected **before** the node is stopped, so nothing waits on typing during downtime.

Other options: `--create-operator`, `--fund 5gen` (owner sends gas money to the new operator), `--validator`, `--owner-account` (default `owner`), `--network` (default `testnet-clarke`), `--rpc`, `--gl-dir` (default `/opt/genlayer/current`), `--env-file`, `--service`, `--state-dir` (default `/root/glv-rotate`), `--epoch-margin` (minutes, default 30), `--ignore-epoch`, `--min-owner-gas`, `--settle`, `--watch`, `--yes`, and the identity flags `--moniker --logo-uri --website --description --email --twitter --telegram --github --extra-cid`.

## The procedure

| # | Where | Step | If it fails |
|---|---|---|---|
| 0 | read-only | **Preflight** (below) | Nothing has changed. Fix what it names. |
| 1 | host | `genlayer account create` for the new operator (only with `--create-operator`) | Nothing on chain. |
| 2 | chain | `genlayer account send` gas money to it (only with `--fund`) | A transfer between your own wallets. |
| 3 | host | Back up `config.yaml`, the node keystore folder and `~/.genlayer/keystores` to `<state-dir>/backup-<time>/` (mode 700/600) | Nothing to undo. |
| 4 | chain | Owner: `genlayer staking initiate-operator-transfer` | Transfer left **pending**, which is harmless (only the owner or the new key can complete it). The node was never stopped. |
| 5 | host | `systemctl stop genlayer-node`, then confirm no `genlayernode run` process is left. **Downtime starts.** | glv-rotate starts the node again. |
| 6 | host | `genlayernode account import` of the new key (same line as the kit's `scripts/import-operator.sh`; the old key stays) | New key file(s) moved out of the keystore into the backup folder, node started on the old config. |
| 7 | host | `config.yaml` `operatorAddress` swapped, written atomically, re-read to confirm | Config restored from the backup. |
| 8 | chain | Owner: `genlayer staking complete-operator-transfer`. **Point of no return.** | Config restored, new key moved out, node started on the old operator. Run `glv-rotate run` again later to resume at step 5. |
| 9 | host | `systemctl start genlayer-node`. **Downtime ends.** | No rollback: the chain has moved on. glv-rotate prints the roll-forward steps; `glv-rotate run` resumes here. |
| 10 | read-only | **Verify** (below) | Roll forward, then `glv-rotate verify`. |
| 11 | chain | Optional: `genlayer staking set-identity`, merged with the current identity | Re-send the old values (saved in `state.json`). |

The order is chosen so the node is down for one stop/start only, and so that everything that can fail (the import, the config edit, the delay check in `complete`) happens **before** the point of no return, while going back is still just "restore and start".

Every state-changing step is printed in full first. Host steps need `yes`. On-chain steps offer `SEND` (glv-rotate submits it), `MANUAL` (glv-rotate prints a paste-ready line for another terminal, waits, then checks the chain itself) or anything else to stop. `--yes` answers every question, on-chain ones included; without it, glv-rotate never submits a transaction you did not type `SEND` for.

### Preflight

- Running as root; `genlayer --version` is 0.40.3 or later (the first with the two-step transfer); the node binary exists.
- `config.yaml` has exactly one `operatorAddress`, and the validator address matches `--validator` if you gave one.
- `node.env` does not set `GENLAYERNODE_NODE_OPERATORADDRESS` or `GENLAYERNODE_NODE_VALIDATORWALLETADDRESS` (they would silently override the edited config). Checked with `grep -c`, which returns a count, never a line.
- Node service active; `/health` on the ops port returns 200; exactly one `genlayernode run` process; no Docker-mode `genlayer-node` container.
- `validator-info --json`: the chain's operator equals the one in `config.yaml`; the validator is not banned; the owner equals the CLI account you named.
- The new operator exists in the CLI (or will be created), is not the current operator, is not the owner, and is not the operator of any validator listed by `staking validators --all --json`.
- Owner balance at least `--min-owner-gas` (default 1 GEN); new and old operator balances shown, with a warning if the old one holds GEN and the new one holds none.
- `epoch-info`: refuses within `--epoch-margin` minutes of the next epoch, unless `--ignore-epoch`.
- **Not checked, and said so:** whether the validator is seated in an active consensus round. Neither the CLI nor a documented endpoint exposes that. The tool keeps the window to one stop/start instead.

### Verify

- `validator-info` operator is the new key, and so is `config.yaml`.
- After `--settle` seconds (default 120): service active, `NRestarts` unchanged, `/health` 200, no `panic` or `fatal` lines in `journalctl` since the start.
- **Signing evidence:** the new operator's transaction count (`eth_getTransactionCount` on the chain RPC) rises within `--watch` seconds (default 900). No rise is a warning, not a failure: a validator with no duties in that window sends nothing. Run `verify` again later.
- **Double-signing alarm:** the old operator's transaction count, read just after the stop, must not rise. If it does, another machine is still running the old key, and verification fails with that message.

## Safety design

- **One key signs at a time.** The node is stopped, and the process count checked, before the new key exists on the node. The old key stops signing on this host before anything changes.
- **Reversible first, irreversible last.** Everything that can go wrong happens before `complete-operator-transfer`. Up to that point, rollback is automatic: restore config, move the new key out, start the node.
- **Honest about the one-way door.** After `complete`, `rollback` refuses and prints roll-forward steps. The staking guide says an operator key must be unused by any validator wallet, "including your own", so rotating back to the old key may be refused by the contract; rotate to another fresh key instead.
- **Resumable.** Progress is saved after every step in `<state-dir>/state.json` (mode 600, addresses and step names only). A failed or interrupted run continues where it stopped. A finished rotation's state is archived so the next rotation starts clean.
- **Secrets.** Passwords come from owner-only files or hidden prompts. Printed commands show `"$(cat /root/owner-password.txt)"` or `<typed at the hidden prompt>`, never a value. Every program's output is scrubbed of every loaded password before it is shown or logged. The log (`rotate.log`) and state file are mode 600. `node.env` is never opened by glv-rotate; a test replaces `open()` to prove it. The genlayer CLI and `genlayernode` only take passwords as command-line options, so while each command runs the value is in its process arguments, visible to root and, without `hidepid`, to other local users. That is the same exposure as the kit's existing scripts and the runbook's `--password "$(cat …)"` advice. Mount `/proc` with `hidepid=2` on a shared box.
- **Allow-list.** glv-rotate can only start `genlayer`, `systemctl`, `journalctl`, `pgrep`, `docker`, `grep` and the node binary. Anything else is refused before it starts.

## Sample output

A full interactive run against the fake host (paths shortened to their real-server equivalents):

```text
glv-rotate 0.1.0 - run

Preflight (read-only)
  [PASS] Running as root
  [PASS] config.yaml: validator 0xAaAa…a001, operator 0xCcCC…c003
  [PASS] genlayer CLI has the two-step operator transfer: 0.40.3
  [PASS] node.env does not override the operator: checked names only, values never read
  [PASS] Node service active: genlayer-node
  [PASS] Health endpoint: /health on port 9153 returned 200
  [INFO] Service restarts since boot: 0
  [PASS] Exactly one node process on this host
  [PASS] Chain operator matches config.yaml: 0xCcCC…c003
  [PASS] Validator not banned
  [PASS] Owner account in the CLI: 'owner' is the wallet owner
  [PASS] New operator account in the CLI: 'operator-new' = 0x1111111111111111111111111111111111111111
  [PASS] New operator unused by current validators: past use cannot be checked from the CLI
  [PASS] Owner has gas: 50.0 GEN
  [INFO] New operator balance: 0.0 GEN
  [PASS] Not near an epoch boundary: next epoch in about 600 min
  [INFO] Seated in an active round: not detectable from the CLI or documented endpoints; the downtime window is kept to one stop/start, and the node simply misses duties during it

The full plan:
   1. [local] Back up config.yaml, the node keystore and the CLI keystores
   2. [chain] Owner starts the operator transfer (on chain)
   3. [local] Stop the node
   4. [local] Import the new key into the node keystore
   5. [local] Point config.yaml at the new operator
   6. [chain] Complete the operator transfer (on chain) - POINT OF NO RETURN
   7. [local] Start the node with the new operator
   8. [check] Verify the chain and the node use the new operator

Step 1/8 [THIS HOST] Back up config.yaml, the node keystore and the CLI keystores
  Why: Copies go to /root/glv-rotate/backup-<time>/ (mode 700). Contents are copied, never shown.
  If it fails: Nothing to undo.
  Type yes to run this step, anything else to stop: yes
  Backed up to /root/glv-rotate/backup-20261203-192116 (config.yaml, node-keystore/, cli-keystores/)
  Copy this folder and your passwords to two places off this server.

Step 2/8 [ON CHAIN] Owner starts the operator transfer (on chain)
  Why: The new key signs a possession proof; the owner submits it to the validator wallet. The old operator stays in charge, so the node keeps signing.
  $ genlayer staking initiate-operator-transfer 0xAaAa00000000000000000000000000000000a001 0x1111111111111111111111111111111111111111 --operator-account operator-new --operator-password "$(cat /root/operator-new-password.txt)" --account owner --password "$(cat /root/owner-password.txt)" --network testnet-clarke
  If it fails: The transfer is left PENDING, which is harmless: only the owner or the new key can complete it. To cancel it, the owner calls cancelOperatorTransfer() on the validator wallet; the genlayer CLI 0.40.3 has no command for that.
  Type SEND to submit it now, MANUAL if you will run it yourself in another terminal, anything else to stop: SEND
  Done (tx 0x0000000000000000000000000000000000000000000000000000000000abc001). validator wallet shows pending operator 0x1111…1111

Step 3/8 [THIS HOST] Stop the node
  Why: Downtime starts here. One process, one key: the old operator stops signing before anything else changes.
  $ systemctl stop genlayer-node
  If it fails: systemctl start genlayer-node (glv-rotate does this for you on a failure).
  Type yes to run this step, anything else to stop: yes
  Node stopped; no genlayernode process left.

Step 4/8 [THIS HOST] Import the new key into the node keystore
  Why: Same command as the kit's import-operator.sh. The old key stays in the keystore.
  $ cd /opt/genlayer/current && /opt/genlayer/current/bin/genlayernode account import --password "$(cat /root/node-password.txt)" --passphrase "$(cat /root/operator-new-password.txt)" --path /root/.genlayer/keystores/operator-new.json -c /opt/genlayer/current/configs/node/config.yaml --setup
  If it fails: glv-rotate moves the newly added keystore file(s) into the backup folder and starts the node on the old config.
  Type yes to run this step, anything else to stop: yes
  Imported into /opt/genlayer/current/data/node/keystore (UTC--2026-12-03--1111111111111111111111111111111111111111)

Step 5/8 [THIS HOST] Point config.yaml at the new operator
  Why: operatorAddress: 0xCcCC00000000000000000000000000000000c003 -> 0x1111111111111111111111111111111111111111 (one line, written atomically).
  If it fails: Restore config.yaml from the backup (automatic on a later failure).
  Type yes to run this step, anything else to stop: yes
  config.yaml operatorAddress is now 0x1111111111111111111111111111111111111111

Step 6/8 [ON CHAIN] Complete the operator transfer (on chain) - POINT OF NO RETURN
  Why: After this the chain only accepts the new operator. It fails if the wallet's operator-transfer delay has not passed yet.
  $ genlayer staking complete-operator-transfer 0xAaAa00000000000000000000000000000000a001 --account owner --password "$(cat /root/owner-password.txt)" --network testnet-clarke
  If it fails: glv-rotate restores config.yaml and starts the node on the old operator. Once it succeeds there is no host-side rollback: the old key is no longer the operator, and the docs say an operator key must be unused, so rotating back to it may be refused.
  This is the point of no return for the old operator key.
  Type SEND to submit it now, MANUAL if you will run it yourself in another terminal, anything else to stop: SEND
  Done (tx 0x0000000000000000000000000000000000000000000000000000000000abc002). validator-info shows operator 0x1111…1111

Step 7/8 [THIS HOST] Start the node with the new operator
  Why: Downtime ends here.
  $ systemctl start genlayer-node
  If it fails: Roll forward: read the logs, fix, start again. The old config would sign with a key the chain no longer accepts.
  Type yes to run this step, anything else to stop: yes
  Node started. Downtime about 0 s.

Step 8/8 [READ-ONLY] Verify the chain and the node use the new operator
  Why: validator-info operator, service active and not restarting, /health 200, the new operator's nonce rising, the old operator's nonce flat.
  If it fails: Read-only.

Verification
  [PASS] Chain operator is the new key: 0x1111…1111
  [PASS] config.yaml operator is the new key
  [PASS] Node service active
  [PASS] Node not restarting: NRestarts 0
  [PASS] Health endpoint: 200
  [PASS] No fatal errors in the log since start
  [PASS] New operator is signing: 2 transaction(s) sent since the restart
  [PASS] Old operator is silent

Rotation complete. Operator is now 0x1111111111111111111111111111111111111111.
Keep the backup in /root/glv-rotate/backup-20261203-192116 until you have copied the new keystore and its password off this server.
Update any dashboard, monitor or note that lists the operator address.
```

When `complete` fails (here the transfer delay has not passed), the rollback runs on its own:

```text
!! complete failed (exit 1): Error: execution reverted: OperatorTransferDelayNotElapsed

Rollback after: complete failed (exit 1): Error: execution reverted: OperatorTransferDelayNotElapsed
  - restore config.yaml from /root/glv-rotate/backup-20261203-192130
  - move the newly imported key file(s) UTC--2026-12-03--1111…1111 out of the node keystore into /root/glv-rotate/backup-20261203-192130
  - systemctl start genlayer-node (old operator)
  --yes given: running it.
  config.yaml restored (operator 0xCcCC00000000000000000000000000000000c003)
  Imported key file(s) moved to /root/glv-rotate/backup-20261203-192130/removed-from-node-keystore
  Node running again on the old operator.
  The on-chain transfer to 0x1111111111111111111111111111111111111111 is still PENDING. That is safe: only the owner or
  the new key can complete it. To cancel it, the owner must call
  cancelOperatorTransfer() on the validator wallet 0xAaAa00000000000000000000000000000000a001;
  the genlayer CLI 0.40.3 has no command for that. Or finish later with
  sudo glv-rotate run (same options): it resumes at the stop step.
```

## Where each call comes from

| Call | Checked in |
|---|---|
| `genlayer staking initiate-operator-transfer [validator] [operator] --operator-account --operator-password --account --password --network --rpc` | genlayer CLI 0.40.3 `src/commands/staking/index.ts` and `setOperator.ts` (`InitiateOperatorTransferAction`) |
| `genlayer staking complete-operator-transfer [validator] --account --password --network --rpc` | same files (`CompleteOperatorTransferAction`); callable by owner or pending operator |
| `genlayer staking set-operator` (not used) | same file: in 0.40.3 it runs initiate + complete in one go and, if complete fails, still exits 0 with a note. glv-rotate uses the two halves so it can stop between them. |
| `genlayer staking validator-info <v> --json` (`operator`, `owner`, `banned`, `identity`) | CLI `stakingInfo.ts` |
| `genlayer staking validators --all --json` (`validators[].operator`) | CLI `validators.ts` |
| `genlayer staking epoch-info` ("Next Epoch: in Xh Ym") | CLI `stakingInfo.ts` `getEpochInfo` |
| `genlayer staking set-identity` (replaces the whole identity) | CLI `staking/index.ts`; the kit's `docs/OPERATIONS.md` |
| `genlayer account list / show / create --name --password --no-set-active / send <to> <amount>` | CLI `src/commands/account/index.ts`, `list.ts`, `show.ts`, `send.ts` |
| `genlayer --version` | CLI `src/index.ts` (`program.version`) |
| Keystore path `~/.genlayer/keystores/<name>.json` | CLI `src/lib/config/ConfigFileManager.ts` |
| Contract: `ValidatorWallet.initiateOperatorTransfer(uint256[2],bytes)`, `completeOperatorTransfer()`, `cancelOperatorTransfer()`, `getPendingOperator() -> (address,uint256)`, `operator()` | genlayer-js 2.2.0 `VALIDATOR_WALLET_ABI` and staking actions; docs.genlayer.com staking guide ("the owner calls `initiateOperatorTransfer` … the owner or the pending operator calls `completeOperatorTransfer`. Only the owner can call `cancelOperatorTransfer`") |
| `getPendingOperator()` selector `0x718cfed3`, read with `eth_call` | keccak-256 of the signature, computed with viem |
| `genlayernode account import --password --passphrase --path -c <config> --setup` | the kit's `scripts/import-operator.sh` |
| Node keystore at `<datadir>/keystore`, ops port 9153 with `/health`; "Never run both nodes with the same operator simultaneously" | docs.genlayer.com/validators/setup-guide |
| Chain RPC `https://rpc.testnet-chain.genlayer.com`, chain 4221 | genlayer-js 2.2.0 `testnetClarke` |
| `systemctl show -p NRestarts --value`, `journalctl --since @<epoch> -o cat`, `pgrep -c -f` | systemd and procps man pages |

## What is not verified

- **Never run on a live validator.** All behaviour above was checked against fakes whose output formats copy the CLI 0.40.3 source.
- Whether Clarke's deployed validator wallets already have the two-step transfer functions. The CLI and SDK target them, but this sandbox cannot reach the chain RPC to read the contract. If `getPendingOperator()` cannot be read, glv-rotate falls back to the CLI's exit code and says so.
- The length of the operator-transfer delay on Clarke. Not in the docs and not readable from the CLI. A non-zero delay makes step 8 fail, which glv-rotate handles by rolling back and letting you resume later.
- Whether the node picks the key named in `operatorAddress` when its keystore holds more than one key. The docs map `operatorAddress` to the signing identity, but do not say so for a multi-key keystore. If the node refuses to start, step 9's roll-forward advice applies.
- What `genlayernode account import --setup` does beyond importing. glv-rotate uses the exact line the kit already uses.
- Whether the node pays gas from the operator key on Clarke (so whether `--fund` is needed).
- Whether rotating back to a previously used operator is refused. The staking guide's rule suggests it is; glv-rotate does not try it.
- Log lines: glv-rotate only looks for `panic`/`fatal` and, as information, the new address. No documented log line proves signing, so the nonce check is the signing evidence.

## Tests

```bash
cd tools/glv-rotate && pytest      # 58 tests
```

`tests/fakecli.py` holds the fake programs and `tests/fakehost.py` lays out a fake `/opt/genlayer/current`, password files and a local HTTP server for `/health` and JSON-RPC. Covered: the dry-run plan; happy paths with `--yes`, interactive answers, and `MANUAL` mode (the printed line is executed through bash); creating and funding the new operator; identity merge; twelve preflight refusals plus the env-override, same-key, missing-account, loose-password-file and no-terminal cases; failure at initiate, stop, import, complete and start, each with its rollback or roll-forward; declining a step and declining the rollback; resuming after a failed complete and after a failed start; a second rotation after a finished one; crash loop, fatal log line, old key still signing elsewhere, no new transactions, RPC down, wrong pending operator; and the secret rules (no password on screen, in the log or in the state file; `node.env` never opened; every printed command passes `shellcheck`).
