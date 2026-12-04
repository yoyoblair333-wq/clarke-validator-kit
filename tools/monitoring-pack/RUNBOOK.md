# Runbook

One paragraph per alert: what it means, then what to do. Commands assume a validator installed with clarke-validator-kit (node as the `genlayer-node` systemd service in `/opt/genlayer`, webdriver in Docker). For a first look at any alert, run the doctor from this repo: `sudo python3 tools/glv-doctor/glv_doctor.py`. It changes nothing and checks most of what is below in one go.

Severity: **critical** means the validator is probably missing work right now. **warning** means it will be if nothing changes. **info** is for your notes.

## Probes (file `host.rules.yml`)

### GenLayerMetricsEndpointDown

**What it means.** Prometheus has not been able to read the node's metrics page on port 9153 for 3 minutes. Either the node is stopped or still starting, or something sits between Prometheus and the port. **What to do.** Run `systemctl is-active genlayer-node`. If it is not `active`, start it with `systemctl start genlayer-node` and read `journalctl -u genlayer-node -n 50 --no-pager` to see why it stopped. If the node is running, test the page on the server with `curl -s localhost:9153/metrics | head`. If that works but the alert stays, the scraper cannot reach the port: when the scraper runs in a Docker container on a bridge network and ufw is on, allow Docker's range to that one port with `ufw allow from 172.16.0.0/12 to any port 9153 proto tcp`.

### GenLayerHealthProbeFailing

**What it means.** `GET /health` on the ops port has not returned a success code for 3 minutes. The node process may be up but it does not consider itself healthy, or the ops server is not answering at all. **What to do.** Look at the last log lines with `journalctl -u genlayer-node -n 50 --no-pager`. Check the webdriver (`docker ps --filter name=genlayer-node-webdriver`) and the link to the chain RPC, since those are the usual causes. If the log shows the node is stuck, restart it with `systemctl restart genlayer-node` and watch it come back. Do not restart again while it is precompiling GenVM after a start; that takes a few minutes.

### GenLayerRPCProbeFailing

**What it means.** A plain `eth_chainId` call to the node's RPC on port 9151 failed, or came back with a chain id other than 0x107d (4221), for 3 minutes. **What to do.** If GenLayerMetricsEndpointDown fires too, the node is down: treat that alert first. If only this one fires, test by hand: `curl -s -X POST -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","method":"eth_chainId","params":[],"id":1}' localhost:9151`. No answer means the RPC server did not start: check `node.rpc.port` in `config.yaml` and the log. A different chain id means the node is configured for another chain: compare `rollup` and `consensus` in `config.yaml` with the kit's `config/config.clarke.yaml`.

### GenLayerNodeFarBehind

**What it means.** The node answers on its RPC, but `gen_syncing` has reported 100 or more blocks behind the chain tip for 10 minutes. A node that far behind cannot take part in consensus on time. This alert uses the documented RPC method, so it works even if the node's metric names change. **What to do.** Check whether the number is falling: run the doctor twice a few minutes apart, or watch the "Blocks behind" panel. Falling means the node is catching up after a restart; wait. Not falling means it is stuck: check the chain RPC link (GenLayerChainRPCUnreachable, and your Conduit key as in the kit's `docs/TROUBLESHOOTING.md` item 4), check CPU and memory, then restart the node.

### GenLayerChainRPCUnreachable

**What it means.** This server could not get an answer from the public chain RPC (`rpc.testnet-chain.genlayer.com`) for 5 minutes. The node needs that link to follow the chain. If this fires alone, the problem is the network path or the RPC provider, not your node. **What to do.** From the server, run `curl -sI https://rpc.testnet-chain.genlayer.com/ | head -n 1`. If it fails, check the server's outbound internet (DNS, the cloud provider's status page). If your server is fine, check the GenLayer Discord for an RPC incident. There is nothing to fix on the node; keep it running so it reconnects when the RPC is back.

### GenLayerRPCSlow

**What it means.** The simplest possible RPC call has taken more than 2 seconds for 10 minutes. It should take milliseconds. The node is overloaded or starved of CPU, memory or disk. **What to do.** Look at the Host row of the dashboard, or run `top` and `free -h`. If the box is swapping (HostSwapHeavy) or the CPU is saturated (HostCPUOverloaded), deal with that. If resources look fine, check GenVMPermitsExhausted and the node log for long-running work.

### MonitoringTargetDown

**What it means.** One of the helpers that feed these alerts (node exporter, cAdvisor or the blackbox exporter) cannot be scraped. The validator itself may be fine, but alerts that depend on that helper are blind until it is back. **What to do.** If you use this pack's compose file, run `docker compose -f docker-compose.yml ps` in the pack folder and restart the one that is down with `docker compose -f docker-compose.yml up -d`. Read its log with `docker compose -f docker-compose.yml logs --tail 30 <service>`.

## Host (file `host.rules.yml`)

### HostDiskSpaceLow

**What it means.** Less than 20% of the root disk has been free for 15 minutes. The node's data and logs grow over time, and a full disk stops the node. **What to do.** See what is large: `df -h /`, `du -sh /opt/genlayer/*` and `docker system df`. Old node release folders and their download archives under `/opt/genlayer`, and unused Docker images (`docker image prune`), are the usual safe wins. Do not delete the node's `data` folder. If the disk is simply too small, grow the volume.

### HostDiskSpaceCritical

**What it means.** Less than 10% of the root disk is free. The node is close to failing on writes. **What to do.** Free space now, using the same steps as HostDiskSpaceLow. If you cannot free enough quickly, attach or grow a volume at your cloud provider before the disk fills. After the node has hit a full disk, check its log on restart for data errors.

### HostDiskWillFillIn24h

**What it means.** At the rate of the last 6 hours, the root disk will be full within a day, and this has been true for an hour. It is an early warning that fires before the free-space alerts. **What to do.** Find what is growing: run `du -sh /opt/genlayer/current/data /opt/genlayer/current/logs /var/lib/docker` twice, an hour apart. Fast log growth usually means the node is logging an error in a loop: read the log and fix the cause. Steady data growth means you need a bigger disk soon.

### HostMemoryLow

**What it means.** Less than 10% of RAM has been available for 10 minutes. The next step is heavy swapping or the kernel killing a process, often the node or the webdriver's browser. **What to do.** Run `ps aux --sort=-%mem | head` to see who holds the memory. If it is the webdriver, `docker restart genlayer-node-webdriver` frees it. If it is the node and it keeps growing, restart the node at a quiet moment and report the growth. If the server has less than the documented 16 GB, resize it.

### HostSwapHeavy

**What it means.** More than half of the swap space has been in use for 15 minutes. Swap is a safety net; a node that lives in it is slow and can miss its deadlines. **What to do.** Same checks as HostMemoryLow. If memory use is normal for your workload and swap is still heavily used, the server needs more RAM.

### HostCPUOverloaded

**What it means.** For 15 minutes the load has been more than 1.5 times the number of CPU cores. Work is queuing. A validator that answers late is counted as idle. **What to do.** Run `top` and see what is using the CPU. Right after a node start, GenVM precompilation is expected and passes in a few minutes. If it is constant, check for a second heavy process on the box, and compare the server with the documented 8 cores.

### HostClockNotSynchronised

**What it means.** The kernel reports that the clock is not being kept in sync by a time service. The clock will drift, which confuses log timestamps and can break TLS connections once the drift is large. **What to do.** Run `timedatectl status`. Turn sync on with `timedatectl set-ntp true` and check again after a minute. If it will not sync, make sure outbound UDP port 123 is allowed by your cloud firewall.

### HostClockDrift

**What it means.** The clock has been more than half a second away from its time source for 10 minutes. **What to do.** Check `timedatectl status` and `timedatectl timesync-status`. Restart the time service with `systemctl restart systemd-timesyncd` (or `chrony` if you use it). If the offset keeps coming back, the server's virtual clock is unstable; raise it with your provider.

### HostRebooted

**What it means.** The server started less than 10 minutes ago. This is a note, not a fault: you rebooted it, or the provider did. **What to do.** Confirm everything came back: `systemctl is-active genlayer-node`, `docker ps`, and the "At a glance" row of the dashboard. The kit's service starts on boot, and the webdriver container has `restart: unless-stopped`. If you did not reboot it yourself, check the provider's event log for the reason.

## Webdriver (file `host.rules.yml`)

### WebdriverContainerMissing

**What it means.** cAdvisor is running but has seen no container named `genlayer-node-webdriver` for 5 minutes. Without it, contracts that read web pages fail with `WEBDRIVER_UNAVAILABLE`. **What to do.** Run `docker ps -a --filter name=genlayer-node-webdriver`. If it exists but is stopped, `docker start genlayer-node-webdriver`. If it is gone, recreate it with `cd /opt/genlayer && docker compose up -d`. Note the limit of this alert: it sees a missing container, not a hung one. A container that is running but `unhealthy` is caught by the kit's `webdriver-watchdog.sh` and by glv-doctor.

### WebdriverContainerRestartingOften

**What it means.** The webdriver container was started 3 or more times in the last hour. The kit's watchdog restarts it when the browser inside hangs, so this means it keeps hanging, or it keeps crashing. **What to do.** Read its log: `docker logs --tail 50 genlayer-node-webdriver`. Check memory (HostMemoryLow) and that the container still has `shm_size: 2gb` in `/opt/genlayer/docker-compose.yaml`. See what the watchdog logged with `journalctl -t gl-watchdog --since "-2 hours"`.

## Node metrics (file `genlayer-node.rules.yml`)

These alerts use the node's own metric names. See the README for how those names were checked and how to confirm them on your node.

### GenLayerNodeMetricsMissing

**What it means.** Prometheus scrapes the node successfully, but the page has no `genlayer_node_blocks_behind` series. Either the node has only just started, or your node version uses different metric names than this pack expects. While this fires, the other alerts in this file cannot fire. **What to do.** Run `curl -s localhost:9153/metrics | python3 scripts/check_metric_names.py` from the pack folder. It lists which names your node exports and which alerts are affected. Check that `metrics.collectors.node.enabled` is true in `config.yaml`. The probe alerts in `host.rules.yml` keep working in the meantime. Please report the missing names so the pack can be fixed.

### GenLayerNodeNotSynced

**What it means.** The node has reported `synced = 0` for 10 minutes: by its own account it is not level with the chain. **What to do.** Look at the "Blocks behind" panel. If the number is falling, the node is catching up; wait. If it is flat or growing, follow GenLayerNodeBlocksBehind.

### GenLayerNodeBlocksBehind

**What it means.** The node has been 5 or more blocks behind the chain tip for 10 minutes. The thresholds (5 and 100) are the ones the GenLayer Foundation's own dashboards use for orange and red. **What to do.** Check the link to the chain RPC first: the "Link to the chain RPC" row, and the alerts GenLayerRollupWebsocketFlapping and GenLayerRollupRPCErrors. Then check CPU and memory on the Host row. A short spell behind after a restart is normal. If the cause is not clear, the node log usually names it: `journalctl -u genlayer-node --since "-15 min" --no-pager | tail -40`.

### GenLayerNodeBlocksBehindCritical

**What it means.** The node has been 100 or more blocks behind for 5 minutes. It is not taking part in consensus in time, and missed turns count toward idleness strikes. **What to do.** Work through GenLayerNodeBlocksBehind now rather than later. If the chain RPC is reachable and the server has free resources, restart the node with `systemctl restart genlayer-node` and watch the number fall. If it does not fall, ask in the validator channel with the output of the doctor attached (it prints no keys or addresses).

### GenLayerNodeHealthDegraded

**What it means.** The node's own health state has been above 0 for 10 minutes. The values are 0 Synced, 1 Degraded, 2 CatchingUp, 3 HopelesslyBehind. **What to do.** For 2 (CatchingUp), watch that blocks behind is falling. For 1 (Degraded), look at the "Node conditions that are not healthy" panel and at GenLayerOperatorConditionUnhealthy, which names the part that is unwell, then read the node log for that part.

### GenLayerNodeHopelesslyBehind

**What it means.** The node reports health state 3: it has decided it cannot catch up by replaying blocks one by one. **What to do.** Read the node log for the reason and for the action it suggests. Check the release notes and the validator channel for the recommended recovery for your version (for example restoring from a snapshot). Do not delete the data folder on your own initiative.

### GenVMPermitsExhausted

**What it means.** GenVM has had zero free execution permits for 2 minutes. Every slot is busy, so new transactions wait, and waiting can turn into timeouts. **What to do.** Check the webdriver first (`docker ps --filter name=genlayer-node-webdriver`), because executions that wait on a hung browser hold their permits. Check that your LLM provider is answering and has credit; slow model calls hold permits too. If both are fine and the CPU is saturated, the server is too small for the load. A node restart clears stuck executions.

### GenLayerNodeRestartingOften

**What it means.** The node's uptime counter went back to zero 3 or more times in an hour. The service is crash-looping; systemd restarts it each time. **What to do.** Read the errors just before each restart: `journalctl -u genlayer-node -p err --since "-1 hour" --no-pager`. Compare them with the kit's `docs/TROUBLESHOOTING.md` (stale GenVM interpreter path, missing key, 401 from the chain RPC). `systemctl show genlayer-node -p NRestarts` shows the count since boot.

### GenLayerConsensusSubmitFailing

**What it means.** Some of the node's submissions to the consensus contract (commits, reveals, proposals) did not succeed in the last 30 minutes. Failed submissions are missed duties. **What to do.** Open the "Consensus submissions per hour, by outcome" panel to see which outcome is rising. Then check, in this order: the operator wallet still has GEN for gas (`genlayer staking validator-info <validator> --network testnet-clarke` and the node's `/balance` page on port 9153), the chain RPC link is healthy, and the node log around the failure time.

### GenLayerOperatorConditionUnhealthy

**What it means.** The node runs its own checks on several parts of itself and publishes each as a condition with a state. One condition has been in a state other than healthy or unknown for 10 minutes. The alert's labels name the condition and the state. **What to do.** Search the node log for the matching line, which carries the reason and a suggested action: `journalctl -u genlayer-node --since "-30 min" --no-pager | grep -i "operator condition"`. Follow that action.

### GenLayerRollupWebsocketFlapping

**What it means.** The node's WebSocket connection to the chain RPC dropped more than 5 times in 15 minutes. Each drop is a gap in which the node hears nothing from the chain. **What to do.** If GenLayerChainRPCUnreachable also fires, it is the provider or the network; wait for it. If not, check your Conduit key and plan limits at app.conduit.xyz, and the server's network. A `401` in the node log means the key is missing or wrong: set it again with `bash /root/setkey.sh`.

### GenLayerRollupRPCErrors

**What it means.** Calls from the node to the chain RPC have been failing at more than one every ten seconds for 10 minutes. The 0.1 per second threshold is a starting point, not a measured limit; adjust it once you know your node's normal rate. **What to do.** Open "Chain RPC errors per second, by fault" to see whether the errors are blamed on the provider or on the chain. Provider faults: check the Conduit status and your key's rate limit. Otherwise read the node log for the failing method.
