#!/bin/bash
# clarke-validator-kit — one-command GenLayer Clarke (testnet) validator node setup for Ubuntu.
# Usage:  sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS> [NODE_VERSION]
# Before running: create owner + operator wallets with the genlayer CLI and register with
# `genlayer staking validator-join`. This script installs and wires the node; it never prints secrets.
set -o pipefail
V="$1"; OP="$2"; ver="${3:-v0.6.1}"
if [[ ! "$V" =~ ^0x[0-9a-fA-F]{40}$ || ! "$OP" =~ ^0x[0-9a-fA-F]{40}$ ]]; then
  echo "Usage: sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS> [NODE_VERSION]"; exit 1
fi
[ "$(id -u)" = 0 ] || { echo "Run as root (sudo)."; exit 1; }
KIT="$(cd "$(dirname "$0")" && pwd)"
exec > >(tee /var/log/clarke-validator-kit.log) 2>&1
export DEBIAN_FRONTEND=noninteractive
step(){ echo; echo "########## $1"; }

step "1/8 packages (docker, python3-yaml, patchelf, ufw)"
apt-get update -qq
# patchelf is REQUIRED: GenVM's setup patches the musl interpreter path of its binaries.
apt-get install -y -qq python3 python3-yaml patchelf ufw curl jq >/dev/null
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
systemctl enable --now docker

step "2/8 swap + firewall (SSH only; node ports stay on localhost)"
if ! swapon --show | grep -q swapfile; then
  fallocate -l 16G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
ufw allow OpenSSH; ufw --force enable

step "3/8 download node $ver and verify checksum"
mkdir -p /opt/genlayer && cd /opt/genlayer
base=https://storage.googleapis.com/gh-af/genlayer-node/bin/amd64/${ver}
tgz=genlayer-node-linux-amd64-${ver}.tar.gz
[ -s "$tgz" ] || curl -fL --retry 3 -o "$tgz" "${base}/${tgz}"
curl -fsSL -o "genlayer-node_${ver}_SHA256SUMS" "${base}/genlayer-node_${ver}_SHA256SUMS"
sha256sum -c --ignore-missing "genlayer-node_${ver}_SHA256SUMS" || { echo "CHECKSUM FAILED - stopping"; exit 1; }
echo "$ver" > VERSION
mkdir -p "${ver}"
tar -xzf "$tgz" -C "./${ver}" --strip-components=1
ln -sfn "/opt/genlayer/${ver}" /opt/genlayer/current

step "4/8 GenVM setup (must run from the REAL versioned dir, not the 'current' symlink)"
cd "/opt/genlayer/${ver}"
python3 "/opt/genlayer/${ver}/opt/genvm/current/bin/setup.py" || { echo "GenVM setup failed - see docs/TROUBLESHOOTING.md"; exit 1; }

step "5/8 node config"
cd /opt/genlayer/current
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
[ -f configs/node/config.yaml ] && cp -n configs/node/config.yaml configs/node/config.yaml.orig
sed -e "s/__VALIDATOR__/${V}/" -e "s/__OPERATOR__/${OP}/" "$KIT/config/config.clarke.yaml" > configs/node/config.yaml

step "6/8 webdriver container + systemd service"
cp "$KIT/docker-compose.yaml" /opt/genlayer/docker-compose.yaml
(cd /opt/genlayer && docker compose up -d)
cp "$KIT/systemd/genlayer-node.service" /etc/systemd/system/genlayer-node.service
umask 077; touch /opt/genlayer/node.env; chmod 600 /opt/genlayer/node.env
systemctl daemon-reload
systemctl enable genlayer-node   # starts on boot; Restart=always restarts it on crash

step "7/8 helper scripts + cron (watchdog every 5 min, monitor every 5 min)"
install -m 700 "$KIT"/scripts/*.sh /root/
echo "$V" > /root/.gl-validator
echo '*/5 * * * * root /root/webdriver-watchdog.sh' > /etc/cron.d/gl-webdriver-watchdog
echo '*/5 * * * * root /root/gl-monitor.sh' > /etc/cron.d/gl-monitor
chmod 600 /etc/cron.d/gl-webdriver-watchdog /etc/cron.d/gl-monitor

step "8/8 done — next steps"
cat <<EOF
Installed node $ver for validator $V (operator $OP).
Now run, in order:
  1. bash /root/setkey.sh          # paste your Conduit RPC key (hidden)
  2. bash /root/setllm.sh          # paste an LLM key, e.g. OpenRouter (hidden)
  3. bash /root/setnodepass.sh     # choose the node keystore password (hidden)
  4. bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
  5. systemctl start genlayer-node && journalctl -u genlayer-node -f
Optional phone alerts: echo <your-ntfy-topic> > /root/.ntfy_topic
EOF
