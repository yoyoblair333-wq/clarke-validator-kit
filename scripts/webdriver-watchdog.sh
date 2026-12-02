#!/bin/bash
# Restarts the GenVM webdriver container if Docker reports it unhealthy or missing.
# Why: the headless Chrome inside can hang while its own health check keeps failing and
# the container is never restarted, causing WEBDRIVER_UNAVAILABLE / "GenVM internal error".
s=$(docker inspect -f '{{.State.Health.Status}}' genlayer-node-webdriver 2>/dev/null)
if [ "$s" = "unhealthy" ] || [ -z "$s" ]; then
  logger -t gl-watchdog "webdriver status=${s:-missing}, restarting"
  docker restart genlayer-node-webdriver >/dev/null 2>&1 || (cd /opt/genlayer && docker compose up -d)
fi
