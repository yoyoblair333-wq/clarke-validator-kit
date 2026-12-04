# monitoring-pack

Ready-to-load Prometheus alert rules, a Grafana dashboard and a runbook for one GenLayer validator host.

The kit already sends a phone alert when the node is down or silent. This pack is the next step: it watches the things that go wrong *before* the node is down (disk filling, falling behind the chain, the webdriver restarting, the chain RPC link dropping) and gives each alert a paragraph that says what it means and what to do.

## What is in it

| File | What it is |
|---|---|
| `prometheus/rules/host.rules.yml` | 18 alerts that need **no GenLayer metric names**: scrape status, HTTP probes of `/health` and the RPC, a sync check through the documented `gen_syncing` RPC call, host disk / memory / swap / CPU / clock, and the webdriver container |
| `prometheus/rules/genlayer-node.rules.yml` | 12 alerts on the node's own metrics: blocks behind, sync flag, health state, GenVM permits, restarts, consensus submissions, self-reported conditions, chain RPC errors and WebSocket drops |
| `prometheus/tests/*.test.yml` | promtool unit tests for all 30 alerts |
| `prometheus/prometheus.yml` | Example scrape config with the eight jobs the rules expect |
| `blackbox/blackbox.yml` | Three probe modules: health, chain id, and "within 99 blocks of the tip" |
| `grafana/genlayer-validator.json` | Dashboard: 28 panels in 7 rows |
| `grafana/provisioning/` | Makes Grafana load the data source and the dashboard on start |
| `docker-compose.yml` | Optional local stack (Prometheus, node exporter, cAdvisor, blackbox exporter, Grafana), all on `127.0.0.1` |
| `RUNBOOK.md` | One paragraph per alert |
| `metrics.json` | Every metric name the pack uses and where the name was checked |
| `scripts/check_metric_names.py` | Reads your node's `/metrics` page and says which of the pack's node metrics it exports |
| `scripts/get-tools.sh` | Downloads promtool and blackbox_exporter into `.tools/` for the tests |

## Which metric names are verified, and how

This is the part to read before you trust an alert.

**Verified, standard exporters (18 names).** `up`, `probe_success`, `probe_duration_seconds`, the `node_*` names from node exporter and the `container_*` names from cAdvisor are long-standing standard names. The three blackbox probe modules were also run for real against a local test server (see Tests).

**Verified by documentation (1 name).** `genlayer_node_uptime_seconds` appears as the example query on docs.genlayer.com/validators/monitoring, along with the `genlayer_node_` prefix, the port (9153) and the path (`/metrics`).

**Taken from the Foundation's own monitoring repo, not yet confirmed on a live node (15 names).** The official docs do not list the node's metric names. The GenLayer Foundation's public repo `github.com/genlayer-foundation/monitoring` (read at commit `3f8ec09`, 26 November 2026) uses these names in its own dashboards, alert rules and notes, which is strong evidence the node exports them:

`genlayer_node_info`, `genlayer_node_blocks_behind`, `genlayer_node_synced`, `genlayer_node_latest_block`, `genlayer_node_synced_block`, `genlayer_node_health_state`, `genlayer_node_genvm_permits_current`, `genlayer_node_genvm_executions_total`, `genlayer_node_consensus_submit_total`, `genlayer_node_operator_condition_state`, `genlayer_node_cpu_usage_percent`, `genlayer_node_memory_percent`, `genlayer_node_disk_usage_percent`, `genlayer_rollup_ws_disconnections_total`, `genlayer_rollup_rpc_errors_total`.

The pack's author has **not** read these off a live node's `/metrics` page. Still to be confirmed on a real validator:

- that node v0.6.1 on Clarke exports each of the 15 names;
- the label names the rules rely on: `component="node"` on uptime, `outcome` on consensus submissions, `condition` and `state` on operator conditions, `fault` on RPC errors, `version` on node info;
- the meaning of `genlayer_node_health_state` values (0 Synced, 1 Degraded, 2 CatchingUp, 3 HopelesslyBehind, as written in the Foundation's notes).

To confirm on your node, which takes a few seconds and changes nothing:

```bash
curl -s http://127.0.0.1:9153/metrics | python3 scripts/check_metric_names.py
```

It prints `FOUND` or `MISSING` for each name and lists the alerts that depend on a missing one.

The pack is built so that a wrong name cannot leave you unwatched:

- The two rule files are separate. `host.rules.yml` uses none of the 15 names and a test enforces that. Node down, RPC down, far behind, disk, memory and webdriver are all covered there.
- `GenLayerNodeMetricsMissing` fires when the node is scraped but the sync metric is absent, so a name mismatch shows up as an alert instead of as silence.
- Dashboard panels built on the 15 names say so in their description.

No metric names were taken from this kit's own configs: the kit turns the metrics endpoint on but names no metrics.

## Install

### A. You already run Prometheus and Grafana

1. Copy `prometheus/rules/*.rules.yml` into your rules folder and add the scrape jobs from `prometheus/prometheus.yml`. Keep the job names, and give every target of one validator the same `host` label: the rules and the dashboard join on it.
2. Add the modules from `blackbox/blackbox.yml` to your blackbox exporter.
3. Reload Prometheus.
4. In Grafana: Dashboards, New, Import, upload `grafana/genlayer-validator.json`, choose your Prometheus data source.

If your Prometheus runs **in a Docker container on a bridge network** on the validator and ufw is on, it will not reach the node's port 9153 until you allow Docker's range to that port: `sudo ufw allow from 172.16.0.0/12 to any port 9153 proto tcp`. This is the same problem the official Alloy container hits; `tools/glv-doctor` detects it.

### B. You have nothing yet

On the validator, as root:

```bash
cd clarke-validator-kit/tools/monitoring-pack
docker compose -f docker-compose.yml up -d
```

Then, from your own computer:

```bash
ssh -L 3000:127.0.0.1:3000 root@YOUR-SERVER
```

and open http://localhost:3000 (Grafana's first login is `admin` / `admin`; it asks you to change it). The dashboard is under Dashboards, "GenLayer validator".

Every service in that stack uses host networking and listens on `127.0.0.1` only. Nothing is published to the internet and no firewall change is needed. Prometheus keeps 30 days of data. **This compose file has not been run by the author** (see Tests); read it before you use it, and check the extra memory (roughly half a gigabyte for the five services is a reasonable expectation, not a measurement) against your server's headroom.

Sending alerts to your phone or chat needs an Alertmanager or Grafana contact point. That is your choice and is not part of this pack. The kit's ntfy alerts keep working alongside it.

## Usage

- **Dashboard.** The top row answers "is it fine right now" in six tiles. Below it: sync, work (GenVM and consensus), the link to the chain RPC, the host, the webdriver container, and the node's own view of its resource use. Pick the validator with the Host drop-down.
- **Alerts.** Each alert carries a `severity` label (`critical`, `warning` or `info`) and a `runbook` annotation that points to its paragraph in `RUNBOOK.md`.
- **Thresholds.** Disk 20% / 10% free follows this kit's operations guide. Blocks behind 5 / 100 follows the bands in the Foundation's dashboards. The others (RPC slower than 2 s, more than 5 WebSocket drops in 15 minutes, more than 0.1 chain RPC errors per second, 3 restarts an hour) are starting points chosen by the author, not measured on a live validator. Change them once you know what is normal for your node.

## Sample

One alert as Prometheus loads it:

```yaml
- alert: GenLayerNodeFarBehind
  expr: probe_success{job="genlayer-sync"} == 0 and on(host) probe_success{job="genlayer-rpc"} == 1
  for: 10m
  labels: {severity: critical}
  annotations:
    summary: "Node is 100 or more blocks behind on {{ $labels.host }}"
    description: "The RPC answers, but gen_syncing has reported blocksBehind of 100 or more for 10 minutes."
    runbook: "RUNBOOK.md#genlayernodefarbehind"
```

`check_metric_names.py` on the test fixture that imitates a node without the newer metrics:

```
FOUND    genlayer_node_blocks_behind
MISSING  genlayer_node_consensus_submit_total  (alerts: GenLayerConsensusSubmitFailing)
FOUND    genlayer_node_cpu_usage_percent
...
MISSING  genlayer_node_health_state  (alerts: GenLayerNodeHealthDegraded, GenLayerNodeHopelesslyBehind)
...
12 of 16 GenLayer metric names used by this pack were found.
Alerts and panels that use a MISSING name will stay empty on this node version.
```

## Tests

```bash
cd tools/monitoring-pack
bash scripts/get-tools.sh        # promtool 2.53.0 and blackbox_exporter 0.25.0 into ./.tools
python3 -m pytest                # needs PyYAML
```

**40 pytest tests, all passing**, run in a build sandbox on Ubuntu 24.04 (Python 3.13). What they do:

- **promtool check:** both rule files and the example `prometheus.yml` are accepted by promtool 2.53.0 (30 rules found).
- **promtool unit tests:** 37 test groups with 68 checks, all passing. Each of the 30 alerts has a case where it must fire and, where it has a waiting time, a check that it has not fired too early. Both files have a "healthy, nothing fires" case. Extra cases: no swap configured does not fire the swap alert; cAdvisor being down does not claim the webdriver is gone; RPC down fires the RPC alert and not the sync alert; 3 blocks behind fires nothing; 7 blocks behind fires the warning but not the critical.
- **Probes, for real:** blackbox_exporter 0.25.0 was started with `blackbox/blackbox.yml` and pointed at a small local test server. 12 cases: the sync probe passes at 0, 4 and 99 blocks behind and fails at 100, 150 and 25000; the chain-id probe passes for `0x107d` and fails for `0x1` and `0x107d0`; the health probe passes on 200 and fails on 503 and 500.
- **Dashboard:** valid JSON; panel ids unique; all 28 panels sit on the 24-column grid without overlapping; every panel has a data source variable, a unit and a query that filters on `$host`; all 31 queries parse as PromQL in promtool.
- **Consistency:** every metric name in the rules and the dashboard is listed in `metrics.json` and nothing listed is unused; every alert has a severity, three annotations and exactly one runbook section; every job the rules mention exists in the example scrape config; the compose stack listens on localhost only and pins image versions; no wallet addresses or secrets in the pack.
- **Name checker:** 4 tests on two fixture pages.
- `scripts/get-tools.sh` passes shellcheck 0.11.0 with no findings.

**Not tested:**

- **Nothing here has run against a live validator.** The unit tests feed the rules invented samples, and the label values in them (`condition="rollup_rpc"`, `reason="eof"` and so on) are made up for the tests.
- The dashboard was not loaded into a running Grafana. It is checked for structure and query syntax only (`schemaVersion` 39, written for Grafana 10 and 11).
- `docker-compose.yml` and the Grafana provisioning files were parsed and checked for the properties above, but not started: the sandbox has no Docker.

## Limits

- One host per `host` label. Several validators work if each has its own label value, but the pack has no fleet view.
- The probe modules hard-code chain id `0x107d` (4221). Change `blackbox/blackbox.yml` for another chain.
- That the node answers `eth_chainId` on port 9151, and that `/health` returns a non-2xx code when unhealthy, are assumptions from the kit's config and the docs, not observations. If `GenLayerRPCProbeFailing` or `GenLayerHealthProbeFailing` fires on a node you know is healthy, that assumption is wrong for your version; please report it.
- cAdvisor sees a missing webdriver container, not a hung one. A running but `unhealthy` webdriver is caught by the kit's watchdog and by `glv-doctor`.
- No alert here watches your stake, bans or quarantine. Those live on chain; use `genlayer staking validator-info` or the kit's phone alert.
- The Foundation's monitoring repo has no licence file. This pack copies no file from it; it uses metric and label names only, and the rules, tests, dashboard and runbook were written for this pack.
