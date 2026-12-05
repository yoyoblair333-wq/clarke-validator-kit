# glv-protocol-watch

A phone alert when someone changes the rules on Bradbury or Clarke: an implementation upgrade, a proxy admin change, a staking facet swap, an address-book change, an ownership move, a role grant or a pause. It runs every 10 minutes from a systemd timer, so an operator hears about an upgrade before the next duty instead of finding out from a failed transaction.

Why: [research/upgrade-keys](../../research/upgrade-keys/README.md) found that one address can upgrade the staking and consensus contracts of both live testnets with one call and no on-chain delay, and that a facet swap changes staking logic without any `Upgraded` event. It recommended a watcher (`README.md:101`). The Clarke README announces two changes that have not happened yet: the reserve upgrade from `DeepthoughtReservePlaceholder` to `DeepthoughtReserve` and the governance handoff ("not before epoch 5"). This tool tells you when either one, or anything else, happens.

It uses the same addresses, events and rules as the dashboard's [Protocol Change Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/protocol-changes.html) (rules: [docs/PROTOCOL_CHANGES.md](https://github.com/yoyoblair333-wq/clarke-network-dashboard/blob/main/docs/PROTOCOL_CHANGES.md), pre-registered before either was written).

## What it watches

From genlayer-networks `f1f0c92` (`watchlist.json`, written by `make_watchlist.py`):

| | Clarke | Bradbury |
|---|---|---|
| Proxies (book keys with a `…Implementation` entry; keys at one address count once) | 49 | 40 |
| ProxyAdmins (`…ProxyAdmin` keys) | 49 | none in the book: read from each proxy's admin slot on the first run |
| Beacons (`VestingBeacon`, `ValidatorWalletBeacon`) | 2 | 2 |
| `GovernancePause` | 1 | not deployed |

15 events: `Upgraded`, `AdminChanged`, `BeaconUpgraded`, `Initialized`, `OwnershipTransferStarted`, `OwnershipTransferred`, `RoleGranted`, `RoleRevoked`, `AddressUpdated`, `ProtocolSealed`, `ProtocolPauseBound`, `FacetSet`, `FacetBatchApplied`, `Paused`, `Unpaused`. A log is decoded only if the contract that emitted it declares that event and the log fits the definition exactly; anything else is counted as skipped, never guessed. An `Upgraded` from an address in neither book is reported as unknown and never joined to a book key.

Once a day (and on the first run, and with `--state`) it also reads, for every proxy, the ERC-1967 implementation and admin slot and compares them with the book, and reads `isSealed()`, `manifestCommitment()` and `paused()`. A slot that differs from the book, an unsealed address book, a manifest commitment other than the README's, or a paused contract is an alert.

## What an alert looks like

```
GenLayer Clarke: implementation upgraded: Idleness
new implementation 0x173c…
book implementation 0x22dc4bff75ee480850f8005799563926c64d4e2f
Upgraded 0x86e53f1775bdc173468d4fa2d87154dbbb0889f2, block 840123, tx 0x…
```

Addresses are named from the book (and "deployer", "Governance"), roles from their hash (`0x155e7f76…` is `QUARANTINE_MANAGER_ROLE`), address-book keys from their hash, and a facet swap from the staking function it moves. Changes to code (upgrades, facets, address book, pause) are sent with high priority; ownership and role changes with default priority, except a step of the governance handoff (an owner moving away from the deployer on a ProxyAdmin, the AddressManager or GovernancePause), which is high. Five alerts at most per run, then one summary.

## Install

Nothing to install beyond Python 3.8+ (standard library only). It uses the kit's ntfy topic in `/root/.ntfy_topic`, the same one as the node-down alerts; with no topic file it prints and sends nothing.

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git   # or: git pull
sudo install -d /usr/local/lib/glv-protocol-watch
sudo install -m 644 clarke-validator-kit/tools/glv-protocol-watch/glv_protocol_watch.py clarke-validator-kit/tools/glv-protocol-watch/watchlist.json /usr/local/lib/glv-protocol-watch/
sudo install -m 644 clarke-validator-kit/tools/glv-protocol-watch/systemd/glv-protocol-watch.service clarke-validator-kit/tools/glv-protocol-watch/systemd/glv-protocol-watch.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now glv-protocol-watch.timer
```

The first run records the chain head as its starting point and checks the slots; it does not alert on history. To see history, run it once by hand with `--from-block 713000 --no-alert --dry-run`.

## Usage

```
sudo python3 /usr/local/lib/glv-protocol-watch/glv_protocol_watch.py            # one run, text
... --json                     # the same as JSON
... --state                    # read the slots and views now
... --deployments clarke       # one deployment
... --from-block 713000 --no-alert --dry-run    # read history without alerting or saving
... --rpc https://...          # another RPC (default https://rpc.testnet-chain.genlayer.com, or GLV_RPC)
journalctl -u glv-protocol-watch -n 50      # what the timer saw
```

Exit codes: 0 nothing changed, 1 a change or drift was found (alerts sent; the unit treats it as success), 2 bad arguments, 3 the chain RPC did not answer (nothing is marked as read, so the next run reads the same blocks again).

## Read-only

- RPC methods: `eth_blockNumber`, `eth_getLogs`, `eth_getStorageAt`, `eth_call`, `eth_getBlockByNumber`. Any other method is refused before it is sent. No transaction, no key, no keystore.
- Files: it reads `watchlist.json` and the ntfy topic file (never printed) and writes only its state file, `/var/lib/glv-protocol-watch/state.json` (last block read per deployment, the admins found in slots, when the slots were last checked). The unit runs with `ProtectSystem=strict`.
- Load: one `eth_getLogs` per 5,000 blocks per deployment every 10 minutes, and about 200 reads once a day, 250 ms apart.

## Tests

```bash
cd tools/glv-protocol-watch && python3 -m pytest      # 22 tests, about 90 s, no network
GENLAYER_NETWORKS=<genlayer-networks checkout> python3 -m pytest -k networks   # rebuild watchlist.json and compare
```

The tests run the tool against a fake JSON-RPC server that answers `eth_getLogs` by its filter, the slots and the views, and a fake ntfy server. They cover an upgrade, a facet swap (function named), a two-step ownership move, the governance handoff, a role grant (named from its hash), an address-book update (key named), a pause and the paused state, the reserve upgrade, a factory's own `BeaconUpgraded`, a Bradbury admin found in a slot; the negative controls (an unknown-address `Upgraded` joined to nothing, colliding topics and malformed logs not decoded, a slot equal to the book is no drift, a changed slot is); and the timer behaviour (baseline on the first run, no repeated alerts, nothing marked as read when the RPC is down, five alerts then a summary, read-only methods, the topic never printed, the systemd units). Every topic, slot, selector and hash is recomputed with the tool's own Keccak. `watchlist.json` was compared field by field with the dashboard's `src/protocol-changes/abi.mjs`, which a separate JavaScript extractor writes from the same checkout: no differences.

## Live check (5 minutes, on a standby or any server)

The build machine could not reach the chain RPC, so the chain path has been tested only against the fake server.

1. `python3 glv_protocol_watch.py --deployments clarke --state --no-alert --dry-run --state-file /tmp/pw.json`
2. It should print "first run (baseline at the head), state checked (102 reads)" and "No change". Any line under it is drift from the book: note it.
3. `python3 glv_protocol_watch.py --deployments clarke --from-block 713000 --no-alert --dry-run --state-file /tmp/pw.json`
4. This lists every watched event since Clarke was created, oldest first. The setup events are expected: for each proxy an `Upgraded`, an `AdminChanged`, an `OwnershipTransferred` and an `Initialized`, the staking `FacetSet` events, and "address book sealed". Anything after the "address book sealed" line is a change.
5. Repeat steps 1 to 4 with `--deployments bradbury --from-block 694000`.
6. `rm /tmp/pw.json`. Nothing was written anywhere else and nothing was sent.

## Limits

- Staking routes calls through a selector-to-facet router, so the tool reads `FacetSet` from Staking. Another contract with its own router would be missed.
- The slot check catches a changed implementation or admin, not a behaviour change behind an unchanged slot.
- An alert arrives up to 10 minutes after the block (the timer), plus 2 blocks of confirmation.
