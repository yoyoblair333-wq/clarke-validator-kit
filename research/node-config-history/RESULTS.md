# Results: the node's config.yaml across 17 releases

Pre-registration: `PREREG.md` (commit `12295b1b`, sha256 `f3519a96…9310`), pushed before any
template was diffed. Every number here is recomputed by `verify.py` from `data/`.
0 transactions; nothing was executed but Python reading YAML.

## What was compared

18 templates of `content/validators/config.yaml` (17 node releases from v0.3.7 to v0.6.0,
plus today's docs at `a171ba9e`), 17 steps, each checked against the release notes of the
releases it spans (41 changelog files). Active keys per template: 61 to 75; today 75.

| | Over all 17 steps | Not named in the notes (lenient) | Not named (strict) |
|---|---|---|---|
| Keys added | 43 | 30 | 36 |
| Keys removed | **36** | **26 (72.2%)** | 31 |
| Defaults changed | **16** | **10 (62.5%)** | 10 |

"Lenient" counts a key as named if its last segment appears anywhere in the notes as a whole
word (so `ethereum` in any sentence credits `node.rpc.endpoints.groups.ethereum`); it can only
under-count. "Strict" needs a dotted path or the key in backticks.

## Hypotheses

- **H1 supported.** 26 of 36 removed keys (72.2%) are not named in the notes of the release
  that removed them (threshold 30%).
- **H2 supported.** 10 of 16 changed defaults (62.5%) are not named (threshold 30%).
- **H3 supported.** The step to v0.6.0-rc.1 has 34 active-key changes, more than any other.
- **H4 supported.** Today's template documents 49 keys only as commented examples, among
  them all of `consensus.transaction_cache.*`, `node.rpc.websocket.*`, `node.state.*`,
  `node.trace.*`, `genvm.replay.lane_workers` and `rollup.genlayerchainrpckeyfile`
  (threshold 10).

## What an upgrading operator would have missed

1. **v0.4.1 renamed the chain endpoints without a word in the notes.** `rollup.zksyncurl` and
   `rollup.zksyncwebsocketurl` became `rollup.genlayerchainrpcurl` and
   `rollup.genlayerchainwebsocketurl`. Neither the v0.4.0 nor the v0.4.1 notes name the old
   or new key. The same step replaced `genvm.manage_modules` with `genvm.start_manager` and
   dropped `genvm.bin_dir`, also unnamed.
2. **v0.4.1 turned on the `eth_sendRawTransaction` proxy by default** (`false` → `true` in the
   RPC method list), unnamed in the notes. Of the 16 default changes, 4 change behaviour
   (this one, `genvm.permits` 8 → 32, `genvm.sync_permits` 64 → 256 and
   `consensus.manifestpath`); this is the only one of the 4 the notes skip. The other 12 are
   deployment values (contract addresses, genesis blocks, placeholder text, the GenVM path).
3. **The RPC method allowlist was restructured twice.** v0.5.8 removed the per-method list
   `node.rpc.endpoints.methods.*` (12 keys, 10 unnamed); v0.6.0-rc.1 moved
   `node.rpc.endpoints.groups.<group>` to `node.rpc.endpoints.<group>`. The v0.6.0 notes do
   say this one, and add "the node ignores the old form": a v0.5.14 config that disabled a
   group under `groups:` gets the v0.6.0 default for it after the upgrade unless edited.
4. **Five contract-address keys were removed** (three in v0.3.9, two in v0.5.0) as the
   network moved to one `consensusaddress`, none named. These matter only to someone
   carrying an old config across networks.

## Negative controls

- **NC1 passed.** Every template diffed with itself: 0 changes.
- **NC2 passed.** The planted template (one rename, one default change, one deletion) gives
  exactly those changes, with the rename detected.
- **NC3 passed.** A planted key name is found, `level` is not found inside `levelling`, and
  the environment form `GENLAYERNODE_CONSENSUS_CHAINID` counts.
- **NC4 passed.** `check --mine` on the v0.5.14 template against v0.6.0 reports exactly the 8
  keys the steps removed and did not bring back (`node.dev`, `node.dev.disableSubscription`,
  `node.ops.endpoints.balance` and the five `node.rpc.endpoints.groups*` paths), and 19
  missing keys (`consensus.chainid`, `consensus.manifestpath`, the `genvm.replay` block and
  the flat RPC groups).

## Amendments (dated 6 Dec 2026, after the run)

- **A1.** The optional-key heuristic as frozen nested two commented example blocks under an
  active scalar (`zksync.enabled`), which YAML cannot do. Commented keys whose parent would
  be an active scalar are now discarded with their children. This only affects the optional
  layer (H4: 49 either way above the threshold of 10; the frozen rule gave more keys, not
  fewer).
- **A2.** NC4's "did not add back" counts a key that comes back as a commented example as
  added back, because the operator check accepts documented optional keys.
- **A3.** The split of default changes into behaviour and deployment values (item 2 above)
  is post hoc. Rule: a key whose name contains `address`, or is `genesis`, `root_dir` or
  `consensusaddress`, or whose old or new value is a `0x…` or `TODO…` string.

## Weakest points

- The templates are the node's published examples, not its loader. A key can exist in the
  loader without being in the template, and the notes can describe a change in prose
  without naming the key; the lenient rule catches only the first form of naming.
- Releases with no sync commit are folded into the next one; if a template changed and was
  changed back between two syncs, it is invisible here.
- Whether a removed key is ignored or refused at startup is stated in the notes only for the
  RPC groups. For the rest, test on a non-production node.
