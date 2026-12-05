# Module 8. Self-healing and phone alerts

**Time box: 45 minutes.**

## Goal

Your node restarts itself after a crash or reboot, a hung webdriver is restarted within five minutes, your phone gets a push when the node goes down, stalls or recovers, and GenLayer's monitoring receives both your logs **and** your metrics. You know the one firewall rule monitoring needs and why.

## Why it matters

The worst failures I had were the quiet ones. The headless Chrome in the webdriver container hung, Docker marked the container unhealthy for **about 46 hours** and never restarted it, and contracts failed with `WEBDRIVER_UNAVAILABLE` while everything looked "up". Later, GenLayer's monitoring received our logs but no metrics, and the Portal said "Running node not confirmed", with no error anywhere on the server. Both are fixed by the end of this module.

## Steps

1. **Crash and reboot recovery.** The kit's unit has `Restart=always` and is enabled at boot. Confirm both:

   ```bash
   systemctl is-enabled genlayer-node
   systemctl show -p Restart --value genlayer-node
   ```

   Expected: `enabled` and `always`.

2. **The webdriver watchdog** (troubleshooting entry 3). `restart: unless-stopped` in the compose file only reacts when a container **exits**, not when it turns unhealthy. The kit's `/root/webdriver-watchdog.sh` runs every 5 minutes from `/etc/cron.d/gl-webdriver-watchdog`. When Docker reports the container `unhealthy` or missing, it restarts it and writes a line tagged `gl-watchdog` to the system log. Look at it:

   ```bash
   cat /etc/cron.d/gl-webdriver-watchdog
   docker inspect -f '{{.State.Health.Status}}' genlayer-node-webdriver
   journalctl -t gl-watchdog -n 20 --no-pager
   ```

   Fix by hand at any time with `docker restart genlayer-node-webdriver`.

3. **Phone alerts.** Install the free ntfy app, subscribe to a **long random topic name** (anyone who knows the name can read your alerts), then on the server:

   ```bash
   echo <your-long-random-topic> > /root/.ntfy_topic
   chmod 600 /root/.ntfy_topic
   ```

   `/root/gl-monitor.sh` runs every 5 minutes. It pushes when the node goes **down**, **stalls** (no log line for 15 minutes) or **recovers**, and once when your self-stake reaches 42,000 GEN. Its last view is in `/root/.gl-monitor.state`:

   ```bash
   cat /root/.gl-monitor.state
   ```

   **The limit:** if the whole server dies, the monitor dies with it. Add an outside check too (for example the team's `/status` command in your support group, or the dashboard from module 7).

4. **GenLayer's monitoring (Alloy).** When the team gives you monitoring credentials, the release's `docker-compose.yaml` has an Alloy service under the `monitoring` profile. Put a `.env` next to it in `/opt/genlayer/current` with the values from the team. The docs (`validators/monitoring.mdx`) list six `CENTRAL_*` values (two URLs, two usernames, two passwords) plus `NODE_ID`, `VALIDATOR_NAME` and `NETWORK_NAME`. We set `NODE_ID` to the validator wallet address and `NETWORK_NAME=clarke`. Never print or commit that file. Then:

   ```bash
   cd /opt/genlayer/current
   docker compose --profile monitoring up -d alloy
   ```

5. **The firewall rule monitoring needs** (troubleshooting entry 7). Alloy reaches the node's metrics at `host.docker.internal:9153`. That traffic arrives at the host from a Docker address, and the SSH-only ufw from module 2 drops it. Logs still arrive, because Alloy reads them from a file, so nothing looks wrong. Allow Docker's private range to reach that one port:

   ```bash
   ufw allow from 172.16.0.0/12 to any port 9153 proto tcp comment 'alloy metrics'
   ```

   This does not open 9153 to the internet. A separate trap: ports that Docker **publishes** (such as Alloy's page on 12345) skip ufw entirely. glv-doctor's `mon.alloy_ui` check warns if that page is on all addresses.

6. **Know where to go next.** For a standby server, use the kit's `failover/` folder. It only promotes the standby after the primary is confirmed stopped, because the same operator key must never sign from two places. To test your self-healing on purpose, the kit's `tools/chaos/` has named experiments (including the webdriver hang). It runs dry by default.

## Exercise

**Get an alert on purpose.** With your node in epoch 0 (so no round can be affected), stop it, wait for the push, start it, and wait for the recovery push:

```bash
systemctl stop genlayer-node
```

Wait up to 5 minutes for "Clarke node down" on your phone, then:

```bash
systemctl start genlayer-node
```

**Expected result:** an urgent "Clarke node down (<hostname>)" push within about 5 minutes of the stop, and a "Clarke node UP (<hostname>)" push within about 5 minutes of the start. `cat /root/.gl-monitor.state` then shows `node=up`. If no push arrives, check that the topic in the app is exactly the one in `/root/.ntfy_topic`.

## Self-check

```bash
sudo bash course-check.sh --module 8
```

Expected last line:

```text
=> Module 8: PASS
```

It reuses glv-doctor's `webdriver.health`, `webdriver.watchdog`, `mon.alerts`, `mon.metrics_path`, `mon.alloy` and `mon.alloy_ui`. The watchdog and alerts checks are required here, so a glv-doctor warning on them is a failure for the course. Without Alloy, `mon.metrics_path` and `mon.alloy` stay warnings and the module can still pass.

## Quiz

1. Why doesn't `restart: unless-stopped` fix a hung webdriver, and what does?
2. Logs reach GenLayer's monitoring but metrics don't. What is blocking them, and what is the exact fix?
3. Your server loses power. Which of your alerts still reaches you, and what should you add?

Answers: [`../ANSWERS.md#module-8`](../ANSWERS.md#module-8).

Official reference: genlayer-docs `a171ba9`, `pages/validators/monitoring.mdx`, "Centralized Push to GenLayer Foundation Grafana Cloud (using Alloy)".
