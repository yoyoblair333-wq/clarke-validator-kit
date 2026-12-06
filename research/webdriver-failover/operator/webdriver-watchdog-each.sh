#!/bin/bash
# The kit's scripts/webdriver-watchdog.sh, for every webdriver sidecar instead of one.
# Restarts each listed container that Docker reports unhealthy or missing.
# Why: GenVM (v0.6.0-rc19+) retries a render on the next sidecar when one refuses the connection or
# answers 5xx, but NOT when one hangs (times out). A hung sidecar keeps costing its share of renders
# until something restarts it, and the kit's watchdog only checks genlayer-node-webdriver.
# Cron, every 5 minutes, in place of the single-container watchdog:
#   */5 * * * * /opt/genlayer/webdriver-watchdog-each.sh
CONTAINERS=${WEBDRIVER_CONTAINERS:-"genlayer-node-webdriver genlayer-node-webdriver-2"}
COMPOSE_DIR=${GENLAYER_COMPOSE_DIR:-/opt/genlayer}
for c in $CONTAINERS; do
  s=$(docker inspect -f '{{.State.Health.Status}}' "$c" 2>/dev/null)
  if [ "$s" = "unhealthy" ] || [ -z "$s" ]; then
    logger -t gl-watchdog "webdriver $c status=${s:-missing}, restarting"
    docker restart "$c" >/dev/null 2>&1 || (cd "$COMPOSE_DIR" && docker compose up -d)
  fi
done
