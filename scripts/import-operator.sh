#!/bin/bash
# Imports an operator keystore (made with `genlayer account create`) into the node wallet.
# Needs the Conduit RPC key and GENLAYERNODE_PASSWORD already in node.env.
KS="${1:?usage: import-operator.sh /path/to/operator.json}"
set -a; . /opt/genlayer/node.env; set +a
read -rsp 'Operator keystore password (the one used with genlayer account create): ' P; echo
cd /opt/genlayer/current && ./bin/genlayernode account import --password "$GENLAYERNODE_PASSWORD" --passphrase "$P" --path "$KS" -c /opt/genlayer/current/configs/node/config.yaml --setup
rc=$?; unset P; exit $rc
