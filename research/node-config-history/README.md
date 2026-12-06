# The node's config.yaml across 17 releases, and what the release notes said

**Plain-English headline:** every GenLayer node release publishes a `config.yaml` template.
Diffing all 17 of them (v0.3.7 to v0.6.0) shows 36 keys removed and 16 defaults changed;
26 of the removals (72%) and 10 of the default changes (62.5%) are never named in the release
notes. Among them: v0.4.1 renamed the chain RPC keys (`rollup.zksyncurl` →
`rollup.genlayerchainrpcurl`) and switched the `eth_sendRawTransaction` proxy on by default,
with neither in the notes. The folder ships a small tool that prints every change between
any two releases with "in notes / NOT IN NOTES", and checks your own `config.yaml` against
a release (key names only; it never prints your values).

Pre-registered (`PREREG.md`, pushed before the run), 0 transactions, nothing executed.
Full numbers: `RESULTS.md`.

## Use it before an upgrade

```bash
cd research/node-config-history
python3 scripts/config_history.py releases
python3 scripts/config_history.py diff --from v0.5.14 --to v0.6.0
python3 scripts/config_history.py check --mine /path/to/your/config.yaml --to v0.6.0
```

`check` prints:

- `UNKNOWN  <key>`: your file sets a key the target template does not have, active or as a
  commented example. It was removed or renamed (a "did you mean" hint is shown when a close
  name exists), or it is a typo. For RPC groups the v0.6.0 notes say the node ignores the
  old form, so the setting silently stops applying.
- `MISSING  <key>`: the template has it and you do not; the node's default applies if it has
  one. In v0.6.0 the template leaves `consensus.chainid` and `consensus.consensusaddress` empty for you to fill from your network's page.

Exit code 1 if anything is UNKNOWN. Needs Python 3 and PyYAML (`python3-yaml`).

Example: the v0.5.14 template checked against v0.6.0 reports 8 UNKNOWN keys (`node.dev*`,
`node.ops.endpoints.balance`, the old `node.rpc.endpoints.groups.*` block) and 19 MISSING.

## Findings

| | All steps | Not named in the notes |
|---|---|---|
| Keys removed | 36 | 26 (72.2%) |
| Defaults changed | 16 | 10 (62.5%), of which 1 of the 4 behaviour defaults |
| Keys added | 43 | 30 |

- v0.6.0-rc.1 is the biggest step (34 changes): `genvm.replay.*`, `consensus.chainid`,
  `consensus.manifestpath`, flat RPC groups, `genvm.permits` 8 → 32, `genvm.sync_permits`
  64 → 256.
- Today's template documents 49 keys only as commented examples (transaction cache, RPC
  WebSocket, state pruning, trace retention, the RPC key file). They do not show up in a
  copy-and-edit diff of active lines.

## Reproduce

```bash
python3 -I verify.py      # offline; recomputes every number in README and RESULTS
# from scratch (needs a genlayer-docs clone with history):
python3 -I scripts/fetch_snapshots.py /path/to/genlayer-docs && python3 -I scripts/analyze.py
```

## Files

| Path | What |
|---|---|
| `PREREG.md` | snapshots, rules, H1-H4, NC1-NC4, frozen before the run |
| `RESULTS.md` | results, amendments A1-A3, weakest points |
| `scripts/config_history.py` | the tool (diff, check, releases) |
| `scripts/fetch_snapshots.py`, `scripts/analyze.py` | data collection and analysis |
| `tests/` | 8 unit tests |
| `data/templates/` | the 18 templates, byte-identical to genlayer-docs at the listed commits |
| `data/changelog/` | the 41 validator changelog pages at `a171ba9e` |
| `data/snapshots.json` | release → docs commit, sha256, and the docs commits each step spans |
| `data/nc2_planted.yaml` | the planted control |
| `data/results.json` | everything `verify.py` checks |

Templates and changelogs are from genlayer-docs (GenLayer): text CC-BY-4.0, code MIT
(`data/CC-BY-4.0.txt`, `data/MIT.txt`).
