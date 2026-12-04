#!/bin/bash
# Turn a fresh server into a warm STANDBY for an existing Clarke validator.
# Usage (on the standby, as root):
#   1. sudo bash install.sh <PRIMARY_VALIDATOR_WALLET> <PRIMARY_OPERATOR_ADDRESS>   (from this kit)
#   2. add the keys with setkey.sh / setllm.sh / setnodepass.sh, and import the PRIMARY's operator
#      keystore with import-operator.sh (copy it over with scp; it stays encrypted)
#   3. sudo bash failover/setup-standby.sh root@<PRIMARY_IP>
# The standby keeps everything synced and ready, but its node stays STOPPED until failover.
set -eu
PRIMARY="${1:?usage: setup-standby.sh root@PRIMARY_IP}"
[ "$(id -u)" = 0 ] || { echo "Run as root"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"

# 1. The standby must never run the node on its own. Disable the normal unit and create a standby unit.
systemctl disable --now genlayer-node 2>/dev/null || true
systemctl mask genlayer-node
sed 's/^Description=.*/Description=GenLayer validator node (Clarke) - STANDBY, started only by failover/' \
  /etc/systemd/system/genlayer-node.service > /etc/systemd/system/genlayer-node-standby.service
systemctl daemon-reload   # standby unit is deliberately NOT enabled

# 2. A dedicated SSH key the standby uses to health-check and fence the primary.
[ -f /root/.ssh/failover_key ] || ssh-keygen -t ed25519 -N '' -f /root/.ssh/failover_key -C clarke-failover >/dev/null
echo; echo "Add this public key to the PRIMARY's /root/.ssh/authorized_keys:"; cat /root/.ssh/failover_key.pub; echo

# 3. Config + scripts + cron (every minute).
[ -f /etc/clarke-failover.env ] || sed "s#^PRIMARY_HOST=.*#PRIMARY_HOST=$PRIMARY#" "$HERE/failover.env.example" > /etc/clarke-failover.env
chmod 600 /etc/clarke-failover.env
install -m 700 "$HERE/failover-watch.sh" /usr/local/bin/clarke-failover-watch
install -m 700 "$HERE/failback.sh" /usr/local/bin/clarke-failback
echo '* * * * * root /usr/local/bin/clarke-failover-watch' > /etc/cron.d/clarke-failover
chmod 600 /etc/cron.d/clarke-failover
echo "Standby armed. Test the link from here:  ssh -i /root/.ssh/failover_key $PRIMARY systemctl is-active genlayer-node"
echo "Events log: /var/lib/clarke-failover/events.log"
