# glv-doppelganger pre-registration

Written and committed **before any code of the tool, its tests or its data generator exists**. Results are reported against this file as written. Any later change is listed under "Deviations" in the README with its reason.

Backlog item 76, Round 8: "Is another copy of my validator signing? A doppelganger guard that reads the chain before a node starts." Portal category: Tooling for running a Validator.

## 1. Pinned sources

| Source | Commit | Used for |
|:--|:--|:--|
| genlayerlabs/genlayer-networks | `f1f0c92` | `clarke/abi/ConsensusMainWithFees.sol/ConsensusMainWithFees.json` event signatures: `VoteCommitted` (line 1012), `VoteRevealed` (1049), `TribunalAppealVoteCommitted` (844), `TribunalAppealVoteRevealed`, `TransactionActivated`, `TransactionLeaderRotated`, `TransactionLeaderReplaced`, `ValidatorReplaced`, `TransactionReceiptProposed`, `AppealStarted`; `clarke/testnet_deployments.json:97` (`ConsensusMainWithFees` = `0xa44222E0beDaB12329557499ae6E555b1c9D02ee`) |
| genlayerlabs/genlayer-docs | `264e880` | `understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing.mdx:15` (failure to reveal a committed vote: a stake slash and a strike), `:21` (three strikes in an epoch: excluded for this epoch and the next); `pages/validators/setup-guide.mdx:879` |
| this kit | `136add95` | `failover/README.md` (fencing by control), `failover/setup-standby.sh` (`genlayer-node-standby.service`), `systemd/genlayer-node.service`, `scripts/gl-monitor.sh` (ntfy topic in `/root/.ntfy_topic`), `config/config.clarke.yaml` (chain RPC URL) |

### Premise corrections, declared up front

- The backlog entry cites genlayer-docs `a171ba9`. That commit is not in the local clone; `264e880` is used. At `264e880`, `slashing.mdx:15` and `:21` say what the entry says.
- The entry says the validator docs say nothing about running two nodes. At `264e880` that is not quite true: `pages/validators/setup-guide.mdx:879` says "Never run both nodes with the same operator simultaneously" (in the key-restore section). The docs still give no way to **check** that no other copy is running, and say nothing about what happens if two run. The draft docs paragraph is written against that.
- Which address the `validator` field of the vote events holds (validator wallet or operator) is not stated in the ABI. The tool matches **both** addresses from `config.yaml`. The tests cover both.
- Whether two live copies are slashed, or only spoil each other's nonces, is not documented. The README will not claim a penalty. The harm it can cite is missed duties, strikes and the failure-to-reveal slash (`slashing.mdx:15`).

## 2. What the tool does (frozen)

`glv-doppelganger` is read-only. It sends only these JSON-RPC methods to the chain RPC: `eth_chainId`, `eth_blockNumber`, `eth_getBlockByNumber`, `eth_getLogs`, `eth_getTransactionCount`, `eth_getTransactionByHash`. Any other method is refused before it is sent. It never opens `node.env`, a keystore or a password file, and sends no transaction. Studionet and chain budget: **0 transactions**.

Inputs: `config.yaml` (chain RPC URL, `validatorWalletAddress`, `operatorAddress`), each overridable by flag. "Our addresses" = {validator wallet, operator}.

"Locally sent" hashes: every `0x` + 64 hex token in the local node's journal (`journalctl -u <unit> --since -7d -o cat`), or in a file given with `--sent-log`. Only set membership is used. The set is never printed, only its size.

### 2.1 Signals

Observation starts at head block `B0` at time `T0`. Only blocks after `B0` are examined.

- **S1 nonce:** `eth_getTransactionCount(operator, "latest")` rises above its value at `T0`. The tool then reads every block after `B0` (full transactions) to find the transactions sent from the operator. Each one whose hash is locally sent is **own-late**; any other is **foreign**. If the rise is larger than the number of transactions found (`unexplained > 0`, for example because the scan cap of `--max-scan-blocks`, default 2000, was hit): if `unexplained` is no more than the operator's in-flight count at `T0` (`pending − latest`) it is own-late, otherwise foreign.
- **S2 vote:** a `VoteCommitted`, `VoteRevealed`, `TribunalAppealVoteCommitted` or `TribunalAppealVoteRevealed` log from the consensus contract whose `validator` topic (topic 2 in all four) is one of our addresses. Own-late if its transaction hash is locally sent, otherwise foreign.
- **S3 duty done:** an assignment names one of our addresses in the window (`TransactionActivated.leader`, `TransactionLeaderRotated.newLeader`, `TransactionLeaderReplaced.newLeader`, `ValidatorReplaced.newValidator`, an entry of `TransactionReceiptProposed.validators[]` or `AppealStarted.validators[]`), and the duty is then done: an S2 vote for that `txId`, or a `TransactionReceiptProposed` for a `txId` whose latest leader assignment in the window names us and whose transaction (read with `eth_getTransactionByHash`) was sent from the operator. Foreign unless its hash is locally sent.

**Duties covered** = number of distinct `txId`s with an assignment naming one of our addresses in the window.

### 2.2 Window rule

- Over the last 7 days (start block found by binary search on block timestamps), read the S2 vote logs naming our addresses (`eth_getLogs` in chunks, halving the chunk on an RPC error down to 1 block). Each distinct block holding one is one own duty.
- `G` = the longest gap in seconds between consecutive own-duty blocks. Block timestamps are interpolated from the two binary-search anchors; the five largest gaps by block count are then re-measured with exact timestamps, and `G` is the largest exact value among them.
- Window = `min(900, max(60, 2 × G))` seconds. The 60-second floor is an addition (the entry gives none) so the window always spans several blocks.
- Fewer than 2 own duties in 7 days: window = 900 s, noted as "no duty history".
- `--window SECONDS` overrides the rule; the report says it was overridden.
- `--settle SECONDS` (default 0): foreign evidence in a block with timestamp before `T0 + settle` counts as **settle-period** evidence, not window evidence. Meant for failover, where the fenced primary's last transactions may land after the fence.

### 2.3 Decision table (first matching row wins)

| # | Condition | Answer | Exit |
|:--|:--|:--|:--|
| 1 | The local node unit (`--unit`, default `genlayer-node`) is `active` | WAIT (`local_running`) | 1 |
| 2 | Any foreign S1, S2 or S3 evidence in a block at or after `T0 + settle` | REFUSE (stops watching at once) | 3 |
| 3 | An RPC failure left the reading incomplete (start or during) | WAIT (`rpc_error`) | 1 |
| 4 | Own-late evidence, or foreign evidence only in the settle period | WAIT (`own_late` / `settle_activity`) | 1 |
| 5 | Duties covered = 0 and `--allow-quiet` not given | WAIT (`quiet_window`) | 1 |
| 6 | Otherwise | START | 0 |

Exit 2 = bad arguments or missing configuration. Row 2 is checked after every poll, so a REFUSE found before a later RPC error stands. The answer, the reason, the window (with `G`, its source and duties covered) and every piece of evidence (block, transaction hash, event, `txId`) are printed, as text or with `--json`. Addresses are printed shortened unless `--full-addresses`.

REFUSE sends an urgent ntfy alert through the kit's existing channel (`/root/.ntfy_topic`, or `NTFY_TOPIC` in the environment). The tool never touches keys.

### 2.4 Watch mode

`--watch` runs beside a live node. Each poll it reads new S2 vote logs naming our addresses. A vote whose transaction hash is not in the locally sent set within `--grace` seconds (default 120) of being seen is foreign: urgent alert, once per transaction. With `--duration`, the run ends after that many seconds, exit 3 if any foreign vote was found, else 0.

### 2.5 Integration

- systemd drop-ins (in this folder): `ExecStartPre=` for `genlayer-node.service` and for the failover `genlayer-node-standby.service`, with `TimeoutStartSec` above the 15-minute cap, and `RestartPreventExitStatus=2 3` so REFUSE is not retried by `Restart=always` while WAIT is. The failover promote step (`failover-watch.sh` runs `systemctl start genlayer-node-standby`) passes through the standby drop-in without editing the script.
- No file outside `tools/glv-doppelganger/` is changed.

## 3. Hypotheses

Her recorded windows cannot be read from the build machine (no route to the chain RPC). H1 and H2 are therefore judged on **30 synthetic chain histories** served by a fake JSON-RPC server, generated from seeds 1 to 30, modelled as follows (frozen):

- 7 days of history plus the window. Block times drawn per block from {1, 2, 3} s.
- Our validator, while running, does a duty every U(30, 240) s: a `VoteCommitted` then a `VoteRevealed` 8 s later, each a transaction from our operator (nonce +1), hashes in the sent log. Five other validators do the same. The `validator` topic holds the validator wallet.
- The node stops at the end of history; the check starts 5 s later. In the window our validator keeps being assigned (a `TransactionReceiptProposed` listing us and two others, and one `TransactionActivated` naming us as leader in every fourth assignment) every U(30, 240) s; it does not vote. Other validators keep voting.

**H1 (no false REFUSE).** On the 30 clean histories the tool answers START every time. Pass: 30 of 30 START.

**H2 (catches a second signer).** The same 30 histories with a second signer spliced in, starting at U(0, 0.5 × window) after `T0`, doing our duties from then on. Three splice kinds: seeds 1–10 votes from our operator (S1+S2+S3); seeds 11–20 leader duty only: a `TransactionActivated` naming us, then a `TransactionReceiptProposed` sent from our operator, no vote events (S1+S3); seeds 21–30 vote events naming our validator wallet sent from an unrelated address, so our nonce does not move (S2+S3). Pass: 30 of 30 REFUSE, and on every one, detection time minus the timestamp of the first foreign block ≤ `G` for that history (one duty interval).

Poll interval for both: the default, 10 s.

## 4. Negative and positive controls (tests, offline, fake JSON-RPC server)

| ID | Window contains | Expected |
|:--|:--|:--|
| NC1 | Only other validators' votes (one with an address differing from ours in the last hex digit), our assignments, no activity of ours | START |
| NC2 | Our own vote, submitted before the stop (hash in the sent log), mined 20 s after `T0` | WAIT (`own_late`), never REFUSE |
| NC3a | RPC returns errors for every call | WAIT (`rpc_error`), never START |
| NC3b | RPC fails half way through a clean window | WAIT (`rpc_error`) |
| NC4 | No assignment of ours, no activity | WAIT (`quiet_window`); START with `--allow-quiet` |
| NC5 | Local unit is active | WAIT (`local_running`), no chain read |
| NC6 | Foreign vote only inside the settle period | WAIT (`settle_activity`) |
| P1 | Operator transaction not in the sent log, no events | REFUSE (S1) |
| P2 | Vote whose `validator` topic is the operator address | REFUSE (S2) |
| P3 | Leader receipt sent from the operator | REFUSE (S3) |
| P4 | Foreign vote, then the RPC fails | REFUSE |
| P5 | Nonce rises with no transaction found and no in-flight count | REFUSE (S1 unexplained) |
| W1 | Watch: our vote, hash in the sent log | no alert |
| W2 | Watch: vote naming us, hash never logged | one urgent alert after the grace period |
| W3 | Watch: hash logged 60 s after the vote is seen | no alert |

Also tested: only the six allowed RPC methods are ever called; `--sent-log` pointing at `node.env` or a keystore is refused; no planted secret appears in any output; the window rule (cap, floor, override, no history); the topic constants equal keccak-256 of the ABI signatures.

## 5. Real-chain check (not run by the builder)

A read-only, 15-minute run against her standby server, written as a checklist in the README for her to run later. It is not part of H1 or H2. Until she runs it, the report says the tool has not been run against the live chain.

## 6. Reporting

`verify.py` reruns the tests and the H1/H2 bench, checks `MANIFEST.sha256`, the PREREG hash quoted in the README, the topic constants, and file hygiene (listed wording stored as sha256, no key strings from the local key file, no IP addresses other than loopback and Docker's range). It SKIPs, never fails, a check whose inputs are missing.
