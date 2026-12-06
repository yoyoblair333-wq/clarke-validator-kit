# The node metrics reference as a contract

**Plain-English headline:** GenLayer's docs list 90 metrics a validator node exports. The
GenLayer Foundation's own dashboards and alerts use 32 `genlayer_*` names, and 13 of them
(40.6%) are not in that list, including `genlayer_node_info`, which the Foundation's
**Validator Down** alert cannot fire without. The docs' "recommended" Alloy filter would
silently empty the Foundation's three memory alerts. The list also types 14 `_total` metrics
as gauges. This folder has the checker that found all of this; operators can point it at
their own alert rules, Grafana dashboards or a live `/metrics` page.

Pre-registered (`PREREG.md`, pushed before the run), 0 transactions, nothing executed but
Python reading text files. Full numbers and amendments: `RESULTS.md`.

## What was checked

| Corpus | What | Queries |
|---|---|---|
| D | The docs' own PromQL examples (genlayer-docs `a171ba9e`) | 11 |
| F | `genlayer-foundation/monitoring` alerts and dashboards (`3f8ec090`) | 274 (185 PromQL) |
| K | This kit's `tools/monitoring-pack` rules and dashboard | 61 |

against the catalogue parsed from `pages/api-references/genlayer-node/ops/metrics.mdx`
(90 metrics: 53 gauges, 34 counters, 3 untyped; NC2 independent count 90).

## Findings

1. **13 of 32 names the Foundation boards use are not in the reference** (64 uses):
   `genlayer_node_info` (26 uses), the four `genlayer_node_transact_*nonce*` gauges, GenVM
   permits / executions / execution time, `health_state`, and three `genlayer_rollup_*`
   names. Most are probably exported and simply undocumented: `genlayer_node_info` was
   announced in the v0.4.5 changelog. A live scrape settles each one.
2. **The "recommended" keep rule drops metrics the Foundation depends on.** `monitoring.mdx`
   suggests `regex = "genlayer_node_.*"`. That drops `go_memstats_alloc_bytes` (all three
   Foundation memory alerts), `process_resident_memory_bytes`, `go_goroutines`, every
   `genlayer_rollup_*` name and all 11 documented standard names. Suggested instead:
   `genlayer_.*|go_.*|process_.*|promhttp_.*`, which keeps every documented name.
3. **14 gauges named `_total`** in the reference (transactions, state pruning, fee claim).
   The Foundation's "Duties per hour" panels apply `increase()` to five of them (15 uses):
   right if the values only grow, an over-count if they can fall.
4. **More names the reference lacks:** `genlayer_node_transact_reconcile_last_tick_age_seconds`
   (named on the health page) and the `genlayer_node_replay_*` family (v0.6.1 changelog,
   which points to a file outside the docs).
5. **This kit's pack:** 6 of its 15 Foundation-sourced names are among the undocumented ones,
   in 5 alerts. Its other findings (`resets()` on uptime, the `host` target label) are
   intended.
6. Side note: the Foundation's alerts README describes two alerts with queries the JSON
   does not use (blocks-behind, memory). Trust the JSON.

## Use it on your own validator

```bash
cd research/node-metrics-contract
# 1. lint your alert rules and dashboards (exit 1 on findings)
python3 scripts/metrics_contract.py --catalogue data/catalogue.json \
    --rules /etc/prometheus/rules/genlayer.yml --grafana my-dashboard.json --allow-label host

# 2. compare your node's /metrics page with the docs (read-only, a few seconds)
curl -s http://localhost:9153/metrics | \
    python3 scripts/metrics_contract.py --catalogue data/catalogue.json --scrape -
```

The scrape report prints one line per metric: `PRESENT`, `TYPE` (docs and node disagree),
`LABELS` (the node adds a label the docs do not list), `ABSENT` (not exported in this scrape;
appeal and tribunal metrics appear only after their code path runs) and `NEW` (exported,
not in the docs). Run it after each node upgrade.

When the docs change, rebuild the catalogue from a docs checkout:
`python3 scripts/metrics_contract.py --build-catalogue <docs>/pages/api-references/genlayer-node/ops/metrics.mdx > data/catalogue.json`.

## Rules

| Rule | Flags |
|---|---|
| L1 | a `genlayer_*` name not in the reference |
| L2 | `rate`/`irate`/`increase`/`resets` on a gauge |
| L3 (info, `--info`) | a counter used without `rate`/`irate`/`increase`/`resets` |
| L4 | a label the reference does not list for that metric |
| L5 | a label value outside the reference's documented values |

## Reproduce

```bash
python3 -I verify.py                 # recomputes every number in this folder, offline
python3 -I scripts/extract_corpus.py --docs <genlayer-docs> --foundation <monitoring> --kit ../..
python3 -I scripts/analyze.py
```

## Files

| Path | What |
|---|---|
| `PREREG.md` | rules, hypotheses and controls, frozen before the run |
| `RESULTS.md` | every result, H1-H5, NC1-NC3, amendments A1-A5, weakest points |
| `scripts/metrics_contract.py` | the checker (stdlib only) |
| `scripts/extract_corpus.py`, `scripts/analyze.py` | corpus extraction and analysis |
| `tests/` | 13 unit tests |
| `data/catalogue.json` | the parsed reference |
| `data/corpus.json` | every query with file, title and source sha256 (the Foundation repo has no licence file, so its files are not copied) |
| `data/sources/docs/` | the two docs pages, CC-BY-4.0, from genlayer-docs `a171ba9e` |
| `data/results.json` | everything `verify.py` checks |

Docs text from genlayer-docs (GenLayer), CC-BY-4.0 (`data/sources/docs/CC-BY-4.0.txt`).
