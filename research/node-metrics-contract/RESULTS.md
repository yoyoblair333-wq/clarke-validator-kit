# Results: the node metrics reference as a contract

Pre-registration: `PREREG.md` (commit `efc56e9e`, sha256 `7647671b…64f7`), pushed before the
lint ran on any corpus. Every number below is recomputed by `verify.py` from `data/`.
0 transactions; no node, binary or network call was needed.

## The catalogue

`metrics.mdx` at genlayer-docs `a171ba9e` documents **90** `genlayer_*` metrics:
**53** gauges, **34** counters and **3** whose entry gives no type (the operator-condition
bullets `occurrences_total`, `transitions_total` and `last_success_timestamp_seconds`), plus
**12** standard Go, process and promhttp entries. An independent regex count also finds 90
(NC2 passed). The parsed catalogue is `data/catalogue.json`.

**L6, the reference disagrees with itself (H4 supported).** **14** metrics are typed Gauge but
named `_total`: the six `genlayer_node_transactions_*_total`, four `fee_claim_*_total` and
four `state_*_total`. The pruning and fee-claim tables say why ("All are gauges …; the
`_total` ones count since the process started"). A reader writing a query has to guess
whether `rate()` is safe: its reset handling is only correct for a series that only goes up.
No counter lacks the `_total` suffix.

**Names other docs pages mention that the reference lacks.**

| Name | Where it is mentioned |
|---|---|
| `genlayer_node_info` | v0.4.5 changelog: "Add `genlayer_node_info` Prometheus metric exposing node and protocol version" |
| `genlayer_node_transact_reconcile_last_tick_age_seconds` | `ops/health.mdx` (`submission.recovery` condition) |
| `genlayer_node_replay_*` | v0.6.1 changelog: "read `docs/deploy/configuration.md` for the `genlayer_node_replay_*` metrics"; no catalogue name starts with `genlayer_node_replay_` |

## The corpora

| Corpus | Queries | PromQL | LogQL (excluded) | Other (excluded) |
|---|---|---|---|---|
| D, the docs' own examples | 11 | 11 | 0 | 0 |
| F, Foundation alerts and dashboards (`3f8ec090`) | 274 | 185 | 74 | 15 |
| K, this kit's monitoring pack | 61 | 61 | 0 | 0 |

"Other" is Grafana server-side expressions (reduce, threshold, math), which name no metric.

### H1 (expectation, supported): 6 of the kit pack's 15 Foundation-sourced names are not in the reference

`genlayer_node_info`, `genlayer_node_health_state`, `genlayer_node_genvm_permits_current`,
`genlayer_node_genvm_executions_total`, `genlayer_rollup_rpc_errors_total` and
`genlayer_rollup_ws_disconnections_total`. The other 9 are documented. Corpus K uses the
6 in **11** places, among them the alerts `GenLayerNodeHealthDegraded`,
`GenLayerNodeHopelesslyBehind`, `GenVMPermitsExhausted`, `GenLayerRollupRPCErrors` and
`GenLayerRollupWebsocketFlapping`. The pack already says these names were not read off a
live node; this result says the reference does not confirm them either.

### H2 (blind, supported): 13 of the 32 `genlayer_*` names the Foundation's own boards use are not in the reference (40.6%)

| Name | Uses in F |
|---|---|
| `genlayer_node_info` | 26 (every network board, every validator profile, and the **Validator Down** alert) |
| `genlayer_node_genvm_executions_total` | 6 |
| `genlayer_node_genvm_permits_current` | 4 (including the **GenVM Permits Exhausted** alert) |
| `genlayer_node_health_state` | 3 |
| `genlayer_node_genvm_execution_time_seconds_total` | 3 |
| `genlayer_node_transact_stuck_nonce_count`, `_dropped_nonce_count`, `_nonce_gap_size`, `_nonce_desync_delta` | 3 each ("Nonce manager" panel) |
| `genlayer_rollup_rpc_errors_total`, `genlayer_rollup_rpc_request_duration_seconds_bucket`, `genlayer_rollup_ws_disconnections_total` | 3 each |
| `genlayer_node_genvm_executions` | 1 (`general_monitor.json`; every other board uses `_total`) |

64 L1 uses in all. The Validator Down alert multiplies `up == 0` by
`max by (validator_name, network) (genlayer_node_info) * 0 + 1`; if a node does not export
`genlayer_node_info`, the product is empty and the alert cannot fire for it. The name is in
the v0.4.5 changelog, so the node very likely exports it; it is the reference that is behind.

### H3 (expectation, supported): the guide's "recommended" keep rule silences three Foundation alerts

`monitoring.mdx` ships the Alloy rule `regex = "genlayer_node_.*"`, `action = "keep"`,
commented out and labelled "Only keep genlayer_node_* metrics to reduce bandwidth
(recommended)". If an operator turns it on, it drops:

- of the documented names: `genlayer_rollup_ws_head_seeds_total` and all 11 listed standard
  names (12);
- of the names corpus F uses: `go_memstats_alloc_bytes`, `go_goroutines`,
  `process_resident_memory_bytes` and the three `genlayer_rollup_*` names (6). That empties
  the Foundation's **High Memory Usage (>1GB)**, **(>2GB)** and **Critical Memory Usage
  (>3GB)** alerts and the RPC error, RPC latency and WebSocket panels;
- of the names corpus K uses: the two `genlayer_rollup_*` names, so the kit's
  `GenLayerRollupRPCErrors` and `GenLayerRollupWebsocketFlapping` would go quiet.

A keep rule of `genlayer_.*|go_.*|process_.*|promhttp_.*` keeps all 102 documented names (90 plus the 12 standard entries).

### H4 (expectation, supported): 14 L6 inconsistencies (above)

### H5 (blind, supported as registered; no defect on inspection)

Corpus K has 1 L2 and 10 L4 findings, 0 L5. On inspection none is a defect:

- L2: `resets(genlayer_node_uptime_seconds[…])` in `GenLayerNodeRestartingOften`. `resets()`
  counts drops; on an uptime gauge a drop is a restart, which is what the rule wants. The
  Foundation's **Validator Restart Detected** alert uses the same pattern (2 of F's 17 L2).
- L4: `host`, a target label the pack's own `prometheus.yml` adds to every job. The frozen
  list of target labels did not include it. The tool now takes `--allow-label host`.

### The other 15 L2 uses in F

`increase()` over the five `genlayer_node_transactions_*_total` "gauges" in the three
validator-profile boards ("Duties per hour"). If these series only grow, the query gives the
right number and the defect is the type in the reference (or the exporter), not the board.
If they really are gauges that can fall, `increase()` reads each fall as a counter reset and
over-counts. Which one holds needs a live scrape's `# TYPE` line.

### L4, L5

0 in F and 0 in D. No query in any corpus matches on a label or value the reference does not
list, apart from K's `host`.

## Negative controls

- **NC1 passed.** The planted corpus gives exactly the five planted findings (L1-L5), none on
  the two clean look-alikes.
- **NC2 passed.** 90 = 90.
- **NC3 passed.** The docs' own 11 examples give 0 L1, L4 and L5. They give 9 L3 notes: the
  backlog formulas subtract one raw counter from another on purpose. L3 is info-only.

## Side observation (not pre-registered)

The Foundation's `grafana-alerts/README.md` describes two alerts with queries their JSON
does not use. **Node Falling Behind**: the README gives
`count(increase(genlayer_node_blocks_behind[5m]) > 0)` (itself an L2: a node that catches up
to 0 and then lags by 1 block reads as an increase); the JSON alerts when the last value is
above 3. **High Memory Usage (>1GB)**: the README says "at least 3 validators"; the JSON
alerts per validator. Read the JSON, not the README.

## Amendments (dated 6 Dec 2026, after the run)

- **A1.** The catalogue has no histogram, so NC1's clean suffix look-alike uses a standard
  summary's `_count` (`go_gc_duration_seconds_count`). Histogram suffix handling is covered
  by a unit test with a synthetic catalogue.
- **A2.** Not fixed in PREREG: a bullet-shape entry takes its type from its own description
  ("one-hot gauge"); three bullets name neither and are recorded as untyped (skipped by
  L2, L3 and L6).
- **A3.** After the first extraction, Grafana server-side expressions (`__expr__`) and
  dashboard variables' literal values (`custom`, `constant` …) were moved from "PromQL" to
  "other". They name no `genlayer_*` metric, so no finding changed.
- **A4.** The frozen value rule drops tokens that contain a dot, so `genvm.db` and `ops.db`
  are not taken as `directory` values and a matcher `directory="genvm.db"` would be flagged
  L5 in error. No query in any corpus matches on `directory`, so no result is affected.
- **A5.** `--allow-label` was added to the tool after the run. The results above use the
  frozen label list.

## Weakest points

- "Not in the reference" is not "not exported". The 13 names may all exist on a live node;
  this study cannot tell, and says so. The tool's `--scrape` mode answers it on any node in
  a few seconds, read-only.
- Corpus F is a snapshot of one repository at one commit; the Foundation's live Grafana may
  differ.
