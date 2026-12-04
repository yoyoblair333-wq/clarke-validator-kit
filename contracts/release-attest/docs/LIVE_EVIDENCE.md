# ReleaseAttest live evidence: GenLayer studionet

Network: GenLayer studionet. Contract (ReleaseAttest): [`0xd130DfA78e120BFb639D7972Bc88Aa69f4560e80`](https://explorer-studio.genlayer.com/address/0xd130DfA78e120BFb639D7972Bc88Aa69f4560e80). Sender (throw-away key): `0xFF28f3c81579e4CE02855A46e5350C0e22718fbe`.
Run on 2026-12-04 (UTC) with `scripts/live_run.py`; first transaction at 2026-12-04T02:41:02Z, last at 2026-12-04T02:50:35Z. Raw record: [live/run.json](live/run.json).
SHA-256 of the deployed source, equal to `contracts/release_attest.py` in this folder: `53f8583dad597e362223aeafce6a0034163ed67bb703bab51fcfd5902d793f9f`.

6 transactions (1 deploy, 5 attestations). All 6 were decided `MAJORITY_AGREE` and executed `SUCCESS`. Nothing was mocked: each validator fetched storage.googleapis.com, hub.docker.com, api.github.com and raw.githubusercontent.com itself and ran its own model.

## Transactions

| # | What was attested | Call | Consensus (votes) | Transaction |
|---|---|---|---|---|
| 1 | Deploy `contracts/release_attest.py` | deploy | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | [`0x9c0b3c8f…`](https://explorer-studio.genlayer.com/tx/0x9c0b3c8fd4ee5a78f9051ecff7459e7141a9d234bb8ce9e9b6c419ddcbef8f80) |
| 2 | GenLayer node v0.6.1 (current release) | `attest("node", "v0.6.1")` | MAJORITY_AGREE (3 agree, 2 disagree, 0 idle) | [`0x62ce2710…`](https://explorer-studio.genlayer.com/tx/0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b) |
| 3 | GenLayer node v0.6.0 (Bradbury Phase 3 release, long notes) | `attest("node", "v0.6.0")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | [`0x3c3a4081…`](https://explorer-studio.genlayer.com/tx/0x3c3a4081b020ff062657d4e4a2ee05102580eeca29d71dfa168d27ff0dd18c1e) |
| 4 | GenLayer node v0.5.14 (before checksum files existed) | `attest("node", "v0.5.14")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | [`0x7003fac5…`](https://explorer-studio.genlayer.com/tx/0x7003fac50ac1d857a7b193c598dfeb692f0e7baaf716082fb028cc12cbcec9e7) |
| 5 | GenVM v0.3.0-rc7 (GitHub release) | `attest("genvm", "v0.3.0-rc7")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | [`0x974ed7d8…`](https://explorer-studio.genlayer.com/tx/0x974ed7d8e7337064c312f1a4385786a3967744de264738b61ef0d41d50ca98b8) |
| 6 | Node v9.9.9, which does not exist (control) | `attest("node", "v9.9.9")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | [`0x87b6017d…`](https://explorer-studio.genlayer.com/tx/0x87b6017d71580a26dbb3eb97825afa07b04e4d95f9491e9332da2763d97f4086) |

"Idle" is the label the network reported for the remaining validators; we read it as "had not voted when the transaction was decided". That is our interpretation, not something the receipt states. In transaction 2 (node v0.6.1) two validators voted **disagree** and three agreed. The receipt does not say which of the two consensus blocks (facts or extracted changes) they disagreed on, so we do not claim to know.

## What validators agreed on (read back with `attestation(product, tag)`)

| Release | Release | Checksum file | Docker image tag | Notes | Changes (quote-verified) |
|---|---|---|---|---|---|
| node v0.6.1 | found, published 2026-11-25T15:18:58.983Z | found: `genlayer-node_v0.6.1_SHA256SUMS` (4 entries, file sha256 `04f11d8e3e87123d…`) | found: `yeagerai/genlayer-node:v0.6.1` index `sha256:c4b533efc91b…`, platforms linux/amd64, linux/arm64 | found, 979 chars, sha256 `ef44d04370c130ef…` | extracted: 2 breaking, 1 action |
| node v0.6.0 | found, published 2026-11-24T21:40:51.095Z | found: `genlayer-node_v0.6.0_SHA256SUMS` (4 entries, file sha256 `a44ffae4c52a0acf…`) | found: `yeagerai/genlayer-node:v0.6.0` index `sha256:85878e317730…`, platforms linux/amd64, linux/arm64 | found, 10453 chars, sha256 `e1fa6d5d198200a6…` | extracted: 8 breaking, 6 actions |
| node v0.5.14 | found, published 2026-08-05T19:57:34.909Z | absent | found: `yeagerai/genlayer-node:v0.5.14` index `sha256:a4496b014ea5…`, platforms linux/amd64, linux/arm64 | found, 76 chars, sha256 `4c1fa6af1f04c801…` | extracted: 0 breaking, 0 actions |
| genvm v0.3.0-rc7 | found, published 2026-06-19T12:26:42Z | absent | not_applicable | found, 16 chars, sha256 `229550aa9ece1e35…` | extracted: 0 breaking, 0 actions |
| node v9.9.9 | missing | absent | missing | missing | no_notes |

### Artifact hashes

| Release | File | Size (bytes) | SHA-256 | Where the hash comes from | Checked against checksum file |
|---|---|---|---|---|---|
| node v0.6.1 | `genlayer-node-linux-amd64-v0.6.1.tar.gz` | 672120982 | `7edfe06d358311f8e47e181e614edb5173372fcbaea60fe68cf70e6804201922` | checksum-file | n/a |
| node v0.6.1 | `genlayer-node_v0.6.1_SHA256SUMS` | 395 | (none) | (none) | n/a |
| node v0.6.1 | `genlayer-node_v0.6.1_SHA256SUMS.sigstore.json` | 8769 | (none) | (none) | n/a |
| node v0.6.1 | `install.sh` | 19042 | `2fd89182e81eebfbc5b79d71eb32a61a442690b528d756093f390789df093ce4` | downloaded | match |
| node v0.6.1 | `genlayer-node-linux-arm64-v0.6.1.tar.gz` (other platform, listed only in the checksum file) | | `376964afdd733798e117b094bc07045812334a892aa00763ef4f4cbadf45204c` | checksum-file | n/a |
| node v0.6.1 | `genlayer-node-macos-arm64-v0.6.1.tar.gz` (other platform, listed only in the checksum file) | | `4b180f1cf7c1a701911d47009aa9a83bb9de99e972496a4fb86022cebc8cceb4` | checksum-file | n/a |
| node v0.6.0 | `genlayer-node-linux-amd64-v0.6.0.tar.gz` | 672108741 | `514b97129a4b7b29a64fcc32bb918f93ad76cc3d3ca20ca25a68bdf77199ce2d` | checksum-file | n/a |
| node v0.6.0 | `genlayer-node_v0.6.0_SHA256SUMS` | 395 | (none) | (none) | n/a |
| node v0.6.0 | `genlayer-node_v0.6.0_SHA256SUMS.sigstore.json` | 8761 | (none) | (none) | n/a |
| node v0.6.0 | `install.sh` | 19042 | `2fd89182e81eebfbc5b79d71eb32a61a442690b528d756093f390789df093ce4` | downloaded | match |
| node v0.6.0 | `genlayer-node-linux-arm64-v0.6.0.tar.gz` (other platform, listed only in the checksum file) | | `d6d8f0581d68c28ce8985a84121c559d1ec1d89f698d9d7d0bb09e12397beaf1` | checksum-file | n/a |
| node v0.6.0 | `genlayer-node-macos-arm64-v0.6.0.tar.gz` (other platform, listed only in the checksum file) | | `0c18aa1f3b56b66b86fdbb62efcd62a33223a9f92f224344521d7f9e94b1b5b7` | checksum-file | n/a |
| node v0.5.14 | `genlayer-node-linux-amd64-v0.5.14.tar.gz` | 360679746 | (none) | (none) | n/a |
| genvm v0.3.0-rc7 | `genvm-linux-amd64-executor.tar.xz` | 43269944 | `2ed7d6b0c71ef7295a488bab7a2da50fc758fc81349a1ac8da7a77070b31c75a` | github-digest | n/a |
| genvm v0.3.0-rc7 | `genvm-linux-amd64.tar.xz` | 16181364 | `029df682175378b4e0fe311bcfd773a3267ce8a0a926879e73ce9c9474684cb5` | github-digest | n/a |
| genvm v0.3.0-rc7 | `genvm-linux-arm64-executor.tar.xz` | 39392412 | `005f3f3cc168dbe0dc2285cd0796bd4f3e6dfe9d0ad2f2b9a1ae875acd70a7a8` | github-digest | n/a |
| genvm v0.3.0-rc7 | `genvm-linux-arm64.tar.xz` | 15695284 | `1f607e2c1a5c49d9dd6912fdf8526322c8e76372d4faa13cfe8313f02cca9d51` | github-digest | n/a |
| genvm v0.3.0-rc7 | `genvm-macos-arm64-executor.tar.xz` | 3547304 | `3766d464351d37820e913a84e45986466024215408ddc91a53e535ee19b87f69` | github-digest | n/a |
| genvm v0.3.0-rc7 | `genvm-macos-arm64.tar.xz` | 6728400 | `0f4e13fb10b47f6d0de931843190cc923cc77b61c02b2208e2a8a9ebe765732c` | github-digest | n/a |
| genvm v0.3.0-rc7 | `genvm-runners-all.tar.xz` | 134842512 | `e218a1854214681560351051f76fe2b878545cf3409455ef372d57014a88ca67` | github-digest | n/a |

### Breaking changes and operator actions, as stored

Every quote below was found verbatim in the agreed release notes by the contract's own code; the `text` is the leader model's summary.

**node v0.6.1**

- Breaking (notes line 1): "`/health` now returns 503 only for a stuck sync loop, a stuck event router or both chain transports down, so review alert rules and restart policies that read the 503 code (see `docs/api/ops/health.md`)."
- Breaking (notes line 8): "A provider outage, a full disk or a failed submission ledger now reports `degraded` with HTTP 200, not 503"
- Action (notes line 1): "`/health` now returns 503 only for a stuck sync loop, a stuck event router or both chain transports down, so review alert rules and restart policies that read the 503 code (see `docs/api/ops/health.md`)."

**node v0.6.0**

- Breaking (notes line 1): "expect a full resync into a new `genvm.db` that v0.5 cannot read"
- Breaking (notes line 1): "v0.6.0 runs only on the v0.6 consensus contracts (Bradbury Phase 3), and a v0.5 node cannot do its duties there"
- Breaking (notes line 34): "Replace `node.genlayerdb` with `node.genvmdb` and `node.opsdb`: the database is split into `genvm.db` and `ops.db`"
- Breaking (notes line 35): "The node ignores a v0.5 `<datadir>/genlayer.db` and syncs from genesis into a new `genvm.db`"
- Breaking (notes line 37): "Move RPC groups from `node.rpc.endpoints.groups.<group>` to `node.rpc.endpoints.<group>`; the node ignores the old form"
- Breaking (notes line 40): "New `/health` body: a `status` and a `conditions` catalog; `checks` and `genvm_modules` are gone"
- Breaking (notes line 41): "HTTP 503 only for `unavailable`; check liveness probes and alert rules against the new conditions"
- Breaking (notes line 85): "Remove `node.environment`, `node.dev.disableSubscription` and the `doctor --network` flag"
- Action (notes line 1): "Before the first start, use the new Bradbury example config and protocol manifest, set `consensus.genesis`, `consensus.manifestpath`, `consensus.chainid` and `genvm.root_dir`, run `genlayernode doctor`"
- Action (notes line 1): "run `genlayernode doctor`, and expect a full resync into a new `genvm.db`"
- Action (notes line 32): "set `genvm.root_dir: ./opt/genvm/v0.6.0-rc17` or `./opt/genvm/current`"
- Action (notes line 36): "multiply old values by 4"
- Action (notes line 46): "run `sudo chown -R 10001:10001 ./data` once before the first start"
- Action (notes line 48): "The release compose file needs `NODE_PASSWORD` for a validator and has no default `CENTRAL_*` values: set them in `.env`"

node v0.5.14 and GenVM v0.3.0-rc7 were agreed with no breaking changes and no actions. Their notes are "Skip replay check when chain records no result" (v0.5.14) and "Initial release" (GenVM).

## Reads after the writes

| Read | Value |
|---|---|
| `verify_artifact("node", "v0.6.1", "install.sh", "2fd89182e81eebfbc5b79d71eb32a61a442690b528d756093f390789df093ce4")` | `{"expected": "2fd89182e81eebfbc5b79d71eb32a61a442690b528d756093f390789df093ce4", "recorded_at": "2026-12-04T02:41:04Z", "result": "match"}` |
| `verify_artifact("node", "v0.6.1", "install.sh", "0000000000000000000000000000000000000000000000000000000000000000")` | `{"expected": "2fd89182e81eebfbc5b79d71eb32a61a442690b528d756093f390789df093ce4", "recorded_at": "2026-12-04T02:41:04Z", "result": "mismatch"}` |

## Full transaction hashes

1. `0x9c0b3c8fd4ee5a78f9051ecff7459e7141a9d234bb8ce9e9b6c419ddcbef8f80`
2. `0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b`
3. `0x3c3a4081b020ff062657d4e4a2ee05102580eeca29d71dfa168d27ff0dd18c1e`
4. `0x7003fac50ac1d857a7b193c598dfeb692f0e7baaf716082fb028cc12cbcec9e7`
5. `0x974ed7d8e7337064c312f1a4385786a3967744de264738b61ef0d41d50ca98b8`
6. `0x87b6017d71580a26dbb3eb97825afa07b04e4d95f9491e9332da2763d97f4086`

## Cross-checks done outside the chain

* The SHA256SUMS bytes, `install.sh` bytes and Docker Hub / GitHub / GCS JSON used in the unit tests were captured through a separate throw-away probe contract on studionet the same day. The MD5 of the captured SHA256SUMS files equals the `md5Hash` that the GCS listing publishes for them, and the captured `install.sh` hashes to the `install.sh` line of the checksum file, so the fixtures are byte-exact.
* The `sha256` of the v0.6.1 notes agreed on chain (`ef44d043…`) equals `sha256sum` of `content/validators/changelog/v0.6.1.mdx` in a clone of `genlayerlabs/genlayer-docs` at commit `264e880c`.
* The GenVM v0.3.0-rc7 asset hashes agreed on chain equal the `digest` values in the GitHub API answer captured for the tests.

## What this run shows, and what it does not

* Shown live: release found with its publish time (GCS and GitHub), the node checksum file fetched and parsed, `install.sh` downloaded and hashed by validators and matched to the checksum file (v0.6.1 and v0.6.0), "absent" for a release that predates checksum files (v0.5.14), Docker Hub tag digests for three node releases, a clean "missing" for a version that does not exist (all three sources), and quote-verified extraction from both a short (979 chars) and a long (10,453 chars) changelog.
* Not shown live: the "unknown" paths. No source was down or rate-limited during the run, so outages, rate limits, proxy error pages and tampered bytes ran only in the unit tests (mocked HTTP).
* Not shown live: a GitHub release that ships its own checksum file or a small asset without a GitHub digest. GenVM releases have neither, so the download-and-hash path for GitHub assets (which goes through a redirect) ran only in the unit tests.
* Not shown live: that the MD5 cross-check between the GCS listing and the served bytes actually ran inside GenVM. If `hashlib.md5` were unavailable there the contract skips that check rather than failing, and the result would look the same.
* The model's split between "breaking" and "action" is a judgment. For v0.6.1 it filed the `degraded`/HTTP 200 bug fix as breaking. The quote is real; whether it is "breaking" is the model's call, and validators only check that the categories agree in shape and point at overlapping lines.
* Studionet is a test network run by GenLayer. This is not a mainnet, Bradbury or Asimov deployment.
