#!/bin/bash
# Saves GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY into /opt/genlayer/node.env (mode 600) without ever printing it.
read -rsp 'Paste your Conduit API key, then press Enter: ' K; echo
[ -z "$K" ] && { echo 'Nothing entered'; exit 1; }
umask 077; touch /opt/genlayer/node.env
sed -i '/^GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY=/d' /opt/genlayer/node.env
printf '%s=%s\n' 'GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY' "$K" >> /opt/genlayer/node.env; unset K
chmod 600 /opt/genlayer/node.env
echo 'Saved.'
systemctl is-enabled --quiet genlayer-node && systemctl is-active --quiet genlayer-node && systemctl restart genlayer-node && echo 'Node restarted.'
