# Troubleshooting a Clarke validator node

Real problems hit while bringing Clarke validators online, and how to fix each one.

## 1. Node exits right away: "genvm interpreter path is stale"

```
ERR Failed to execute root command error="start lifecycle: starting manager process:
genvm interpreter path is stale (PT_INTERP=/lib/ld-musl-x86_64.so.1 does not exist -
was the genvm tree moved after setup?); re-run the genvm setup in the final install directory"
```

**Cause:** GenVM's `setup.py` patches its binaries so they point at a bundled musl loader. If you run the setup through the `/opt/genlayer/current` **symlink**, or before the tree reaches its final location, the patched path doesn't match where the files actually are.

**Fix:** run the setup from the real versioned directory:

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

## 2. GenVM setup fails: "patchelf is not on PATH"

```
RuntimeError: interpreter /lib/ld-musl-x86_64.so.1 of .../bin/genvm-modules does not exist on
this host, so it must be patched, but patchelf is not on PATH
```

**Cause:** Ubuntu cloud images don't ship `patchelf`.

**Fix:** run `apt-get install -y patchelf`, then re-run the setup from step 1. `install.sh` installs it up front.

## 3. Contracts fail with "GenVM internal error" / WEBDRIVER_UNAVAILABLE

**Cause:** the headless Chrome in the `genlayer-node-webdriver` container hung. Its health check kept failing for about 46 hours, but the container was never restarted, because `restart: unless-stopped` only reacts to the container exiting, not to it being unhealthy.

**Fix:** run `docker restart genlayer-node-webdriver`. `scripts/webdriver-watchdog.sh` does this automatically every 5 minutes.

## 4. Node can't connect: 401 Unauthorized from rpc.testnet-chain.genlayer.com

**Cause:** the node's WebSocket connection needs your own Conduit API key. The CLI works over HTTP without one, which makes this confusing.

**Fix:** in `config.yaml`, set `rollup.provider: conduit`. Then put your key in `node.env` as `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY` (use `scripts/setkey.sh`).

## 5. `genlayer staking validator-deposit` silently does nothing

**Cause:** the owner keystore is locked, and the CLI won't use an interactive password prompt in some terminals.

**Fix:** pass the password from a root-only file so it is never shown:

```bash
genlayer staking validator-deposit <VALIDATOR> --amount 42000gen --network testnet-clarke \
  --account owner --password "$(cat /root/owner-password.txt)"
```

## 6. Running commands over SSH from Windows PowerShell

Wrap the remote command in **single quotes** so PowerShell doesn't expand `$(...)` on your PC. Even then, PowerShell can strip inner double quotes and split on `|`. For anything non-trivial, `scp` a script to the server and run it with `bash`.
