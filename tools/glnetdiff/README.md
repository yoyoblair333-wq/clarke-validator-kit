# glnetdiff: what actually changed between Bradbury Phase 3 and Clarke

**Headline.** Clarke's contract interfaces are a strict superset of Bradbury Phase 3's. Across
the 88 contracts the two deployments share, 12 interface entries were added and **none were
removed, re-typed or changed in mutability**. Clarke adds 20 contracts (the governance stack,
the inflation bridge, a reserve placeholder and two helpers) and drops one test contract. Its
network book has 72 new keys, 3 fewer keys, and 148 of 149 shared keys point at new addresses.
Checked against those books, all 36 contract addresses in the six genlayer-py and genlayer-js
testnet presets match. All 187 entries of the two genlayer-docs protocol manifests match too.
The one strict-subset gap: genlayer-js ships one ConsensusMain error that the books place in a
different contract. A governance proof-of-concept ABI also carries one error that no Clarke
contract has. Everything was independently verified (section 4).

`glnetdiff` is a small command-line tool, standard library only, with no third-party packages.
It reads GenLayer's network books (genlayer-networks), the testnet presets in genlayer-py and
genlayer-js, the network pages and protocol manifests in genlayer-docs, and the vendored ABIs of
the governance proof-of-concept. It turns them into one normalized record per deployment and
prints:

- a **typed diff** between any two deployments. Every item is added, removed or changed, with
  repository, commit, file and line for each side.
- **consistency findings** wherever two sources disagree. Each finding is DRIFT (exit status 1)
  or NOTE (informational), and gives each source's value and exact location.
- a **Markdown changelog** for operators and SDK maintainers ([`results/CHANGELOG.md`](results/CHANGELOG.md)).

What counts as a semantic change was fixed in [`SPEC.md`](SPEC.md) and committed before any
code was written (commit `d8d5174`). The spec also lists every later amendment with its reason.

## 1. What changed, Bradbury Phase 3 to Clarke

Inputs: genlayer-networks `f1f0c92`, genlayer-py `38dc2be`, genlayer-js `v2` @ `87ddb68` and
`feat/testnet-clarke` @ `544b460`, genlayer-consensus-governance `7267ca9`, genlayer-docs
`264e880` (all pinned in [`sources.lock.json`](sources.lock.json)).

| Area | Change |
| --- | --- |
| Contracts (ABI artifacts) | 89 to 108: **20 added**, **1 removed** (`MockOrbitInflationEscrow`), 0 moved |
| Added contracts | `Governance`, `GovernanceVoting`, `GovernanceVotingPower`, `GovernanceClock`, `GovernanceClassRegistry`, `GovernanceCouncilElections`, `GovernanceGESRegistry`, `GovernanceL1Bridge`, `GovernancePause`, `SecurityCouncil`, five governance libraries, `ArbitrumInflationEscrow`, `InflationFeeVault`, `DeepthoughtReservePlaceholder`, `FeeClassificationHelpers`, `IdlenessCrankKernel` |
| Interfaces of the 88 shared contracts | **12 entries added, 0 removed, 0 signature, mutability, output or event-indexing changes** |
| `AddressManager` | +8: protocol pause (`bindProtocolPause`, `protocolPause`, `isLive`, `pausedSince`, `unpausedInstant`, event `ProtocolPauseBound`, errors `ProtocolPaused`, `ProtocolPauseAlreadyBound`) |
| `StakingValidators` and `IGenLayerStaking` | +2 each: `slashSafeBefore(address,uint8)` and error `InvalidSlashChain()` |
| Runtime code (metadata stripped) | 8 shared contracts differ: `AddressManager`, `ConsensusMainWithFees`, `FinalizationPhase`, `IdlenessHelpers`, `Messages`, `SnapshotSelectionKernel`, `StakingValidators`, `TransitionEnforcer` |
| Network book keys | 152 to 221: **72 added** (50 `*ProxyAdmin`, 22 governance, bridge and reserve keys), **3 removed** (`DeepthoughtFoundation`, `MockOrbitInflationEscrow`, `MockOrbitInflationFeeVault`), **148 re-pointed**, 1 unchanged (`Gen`, the GEN token) |
| New aliases | `ConsensusMainProxyAdmin = ConsensusMainWithFeesProxyAdmin`; `DeepthoughtReserveImplementation = DeepthoughtReservePlaceholder` |
| README parameters | added: minimum validators for admission (5), phase timeout bounds, airdrops; changed: epoch 0, inflation (mock escrow to Sepolia GEN over the real bridge), governance (not deployed to deployed) |
| Index | `addressManager` and `consensusCommit` (`8805afb` to `02d00d1`) |

Every one of the 274 items, plus the 1 unchanged key, is in [`results/report.json`](results/report.json)
with its source locations.

## 2. Where the sources disagree

| Check | Result |
| --- | --- |
| C1 SDK preset addresses vs books (6 presets x 6 contracts) | 36 of 36 match |
| C2 SDK preset ABIs are subsets of the deployed ABIs | **4 DRIFT**, one entry: see below |
| C3 SDK chain id, RPC, explorer vs genlayer-docs | all match |
| C4 genlayer-docs AddressManager and chain id vs books | all match |
| C5 genlayer-docs protocol manifests (98 Clarke and 89 Bradbury entries, registry, commitment) | all match |
| C6 README key-address tables vs books | all match; 2 NOTEs (the deployer address is not a book key) |
| C7 `index.json` vs book and `COMMIT` | all match |
| C8 governance proof-of-concept ABIs vs Clarke | **1 DRIFT**, 1 NOTE: see below |
| C9 "Clarke runs the Bradbury Phase 3 contracts" claims | 4 NOTEs: see below |
| C10 EIP-55 checksums of 644 address literals | all valid |
| C11 book keys without a published ABI | 71 NOTEs: 50 `*ProxyAdmin` keys (Clarke); in both books `ConsensusMainImplementation`, `Gen`, `GhostFleetInitialImplementation`, `GhostManagerSupersededRecord`, `ValidatorWalletBeacon`, `VestingBeacon`; in Phase 3 also `DeepthoughtFoundation`, `MockOrbitInflationFeeVault`, and 7 keys whose artifacts are published only in the Clarke folder (5 governance libraries, `FeeClassificationHelpers`, `IdlenessCrankKernel`) |

**C2 (DRIFT x4).** The genlayer-js `ConsensusMain` ABI includes error
`TooFewValidatorsForAdmission(uint256,uint256)`. The ABI is the same object in `testnetClarke`
and `testnetBradbury` on both branches (`src/chains/testnetBradbury.ts` line 254). In both
books this error is in the `Queues` artifact, not in `ConsensusMainWithFees`. It may be there on
purpose, so the client can decode a revert that surfaces through ConsensusMain. Under the strict
subset rule, it is not part of the deployed ConsensusMain interface.

**C8 (DRIFT x1, NOTE x1).** `genlayer-consensus-governance/src/abi/Vesting.json` has error
`GovernanceMemberUnset()` (line 29), which no Clarke artifact contains. The proof-of-concept's
last-resort default `addressManager` (`src/config/chain.ts` line 13) is Bradbury Phase 2's
AddressManager. The comment on that line says so.

**C9 (NOTE x4).** Four places describe Clarke as "the Bradbury Phase 3 contracts":

- the genlayer-py preset comment (`testnet_clarke.py` line 36);
- the genlayer-js preset comment on both branches (`testnetClarke.ts` line 12);
- genlayer-docs `networks.mdx` line 20.

Measured per SDK role:

- `consensusMain`, `consensusData`, `feeManager`, `roundsStorage` and `appeals` have identical
  ABIs in both books.
- `staking` gains 2 entries in Clarke.
- Clarke has 20 contracts that Phase 3 lacks, and 8 shared contracts have different runtime code.

So the claim holds for five of the six narrow SDK ABIs, not for the deployment as a whole. The
Clarke README says the same: Clarke's ABIs "only add to v0.6.0".

### Observations outside the pre-registered checks

Found while reading the diff, and stated here as facts at the pinned commits:

- The Bradbury Phase 3 README (line 19) says the Orbit pipeline "records upgrade state in the
  book (ProxyAdmin keys)". The Phase 3 book has no `ProxyAdmin` key. The Clarke book has 50.
- `scripts/check-chains-drift.mjs` in genlayer-js (`v2` and `feat/testnet-clarke`, lines 26
  and 38) says Bradbury Phase 3 and Clarke are "not in genlayer-networks yet". Both are in
  genlayer-networks at `f1f0c92`.

## 3. How to run it

```sh
./fetch_sources.sh sources                              # git clones at the pinned commits (about 5 s)
python3 -m glnetdiff run --sources sources --out out    # out/CHANGELOG.md and out/report.json; exit 1 on DRIFT
python3 -m glnetdiff run --snapshot <(gunzip -c results/snapshot.json.gz) --quiet   # offline, from the committed snapshot
python3 -m glnetdiff dirs OLD_NETWORKS NEW_NETWORKS --a clarke --b clarke \
    --fail-on book.key_removed,book.key_repointed,entry.removed,entry.signature_changed
python3 verify.py --sources sources                     # re-check everything (section 4)
```

The full real run takes about 1 s (pre-registered limit: 10 s).

**Live mode (untested here).** `python3 -m glnetdiff live --rpc URL --deployment clarke
--sources sources` reads `eth_chainId`, the AddressManager's `manifestCommitment()`,
`getAddress(key)` for every manifest key, and `eth_getCode` for every book address. It then
reports any difference from the book. The chain RPC cannot be reached from the build sandbox,
so live mode has only been exercised against a local mock server (`tests/test_live_mock.py`:
321 calls with a clean book, and exactly 1 failure with one tampered key). Run it on a
validator host. An RPC key can be passed with `--header "X-AccessKey: ..."`; it is never printed.

## 4. How it was checked (independently verified)

`python3 verify.py --sources DIR --write` runs every check below. The results are in
[`results/verify_results.json`](results/verify_results.json).

| Test (pre-registered unless marked) | Result |
| --- | --- |
| Planted fixture: 20 planted changes (entries added, removed and changed; signatures; mutability; outputs; event indexing; contracts; keys; parameter; one non-subset preset ABI; one wrong preset address), plus 5 cosmetic edits that must stay silent | **20 of 20, 0 false positives** |
| Negative controls: 11 single mutations of the real pinned sources, one per check C1 to C11 | **11 of 11** add exactly one finding of the right check and remove none |
| Spot check: 30 changes drawn with `random.Random(19)`, re-checked from the raw JSON by a reader in `verify.py` that shares no code with the tool | **30 of 30** |
| Supplementary (not pre-registered): every reported change re-checked by that reader | **274 of 274** (see SPEC amendment A3) |
| Golden: the committed snapshot re-analysed gives the committed report byte for byte; the snapshot rebuilt from the sources equals the committed one | pass |
| Runtime under 10 s | 0.7 s |
| Supplementary: the TypeScript and Python preset readers compared with Node (esbuild) and with the installed genlayer-py package (`crosscheck/`) | 6 of 6 presets agree on chain id, URLs, every address and every ABI entry |
| `MANIFEST.sha256` covers every file in this folder | pass |

## 5. How GenLayer could adopt it

1. **CI on genlayer-networks.** [`ci/genlayer-networks-check.yml`](ci/genlayer-networks-check.yml)
   is a ready workflow. It fails a pull request that removes or re-points a key, or removes or
   re-types an interface entry, in a deployment that is already published. It also attaches the
   Markdown changelog of a new deployment against the previous one, and fails on DRIFT between
   the books and the SDK presets, docs and manifests.
2. **Generate the "what changed" note.** `results/CHANGELOG.md` is the release note operators
   did not get on 26 Nov. Generating it from the books keeps statements such as "runs the
   Bradbury Phase 3 contracts" from being written by hand.
3. **Extend the SDK drift checks.** genlayer-js already checks addresses and narrow ABIs against
   the live explorer for its own presets. glnetdiff does the same offline, from pinned commits,
   for both SDKs, the docs and the manifests at once.

## 6. Files

| Path | What it is |
| --- | --- |
| `SPEC.md` | pre-registered specification and amendments |
| `sources.lock.json`, `fetch_sources.sh` | pinned inputs and the script that fetches them |
| `glnetdiff/` | the tool: `book.py` (deployment loader), `abi.py`, `diff.py`, `checks.py`, `extract.py`, `pylit.py` (Python presets read with `ast`), `tslit.py` (TypeScript literal reader), `keccak.py`, `report.py`, `live.py`, `__main__.py` |
| `results/` | `report.json`, `CHANGELOG.md`, `snapshot.json.gz` (normalized inputs with the sha256 of every source file read), `verify_results.json` |
| `tests/` | planted fixture and its generator, golden expectations, negative controls, live-mode mock test |
| `crosscheck/` | the Node and genlayer-py cross-checks of the preset readers |
| `ci/` | example CI workflow |
| `LIMITATIONS.md` | what this does not cover |
| `MANIFEST.sha256` | checksums of every file |
