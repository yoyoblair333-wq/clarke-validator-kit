# Operator note: two webdriver sidecars (GenVM v0.6.0-rc19 and later)

Pairs with the kit's `scripts/webdriver-watchdog.sh` and `docs/TROUBLESHOOTING.md` section 3 (the webdriver that hung for 46 hours).

**Not yet for a live node.** Nodes ship GenVM `v0.6.0-rc17` (genlayer-docs `a171ba9`, `validators/changelog.mdx:58`), which reads one `webdriver_host`, and an external GenVM manager must be the shipped one (`:59`). Use this the day a node release ships rc19 or later.

## What a second sidecar buys you, and what it does not

From the measurements in this folder (`../RESULTS.md`), on the rc19 release web module:

- **A sidecar that is stopped, crashes mid-render, or answers 500:** with two sidecars, no render is lost. GenVM retries the render once on the other sidecar.
- **A sidecar that hangs** (frozen, the `docker pause` case, or alive but slower than the 300 s client timeout): a second sidecar does **not** save the renders that start on the hung one. GenVM picks the first sidecar at random and does not retry a timeout, so about 1 in n renders still waits 300 s and abstains (a Timeout vote), for as long as the hung sidecar is left running. With two sidecars that is about half of them.

So the second sidecar replaces nothing in the kit's self-healing. A hang still has to be found and the container restarted, and now there are two containers to watch.

## Set-up

1. Copy `docker-compose.webdriver-2.yaml` next to the node's `docker-compose.yaml`.
2. Add one line to the `.env` file in the same directory:
   `COMPOSE_FILE=docker-compose.yaml:docker-compose.webdriver-2.yaml`
   - Why it matters: every `docker compose` command, including the watchdog's fallback, then sees both sidecars.
3. Start the second sidecar: `docker compose up -d webdriver-container-2`.
4. In the web module config, change one line (the two forms are in `genvm-module-web.two-sidecars.yaml`):
   - node in Docker: `webdriver_host: ["http://webdriver-container:4444", "http://webdriver-container-2:4444"]`
   - binary node: `webdriver_host: ["http://127.0.0.1:4444", "http://127.0.0.1:4445"]`
5. Replace the watchdog cron line with `webdriver-watchdog-each.sh`, which does what the kit's watchdog does for every listed container:
   `*/5 * * * * /opt/genlayer/webdriver-watchdog-each.sh`
   - Why it matters: the kit's watchdog checks only `genlayer-node-webdriver`; a hung second sidecar would never be restarted.
6. Restart the node so GenVM reads the new config.

The second Chrome needs memory (the compose file gives each sidecar `shm_size: 2gb`). On a small host, check free memory before adding it.

## Check it

- `docker ps --filter name=genlayer-node-webdriver` shows two containers, both `healthy`.
- `glv-chaos run webdriver-hang-one-of-two` (with `../chaos/0001-...patch` applied to the kit's `tools/chaos`) freezes the second sidecar and reports whether a watchdog restarted it. With the kit's single-container watchdog the simulated run ends FAIL; with `webdriver-watchdog-each.sh` it ends PASS.
- In the GenVM logs, `webdriver failed, retrying on the next one` (audience `operator`) means a failover happened; `host` names the sidecar that failed.

## Related

A separate report about the shared webdriver went privately to the GenVM maintainers. This note covers only what happens when your own sidecars fail.
