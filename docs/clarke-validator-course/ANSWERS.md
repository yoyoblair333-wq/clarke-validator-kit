# Quiz answers

Try each quiz before you read these.

## Module 1

1. The **validator wallet**. It is the contract created at join, and your stake and identity live there.
2. The **operator** key must be inside the node: it signs consensus work. The **owner** key is better kept off the server: it controls the stake, and the docs say it should never touch the server.
3. **No.** GEN in the owner wallet is only a balance. It becomes self-stake when you run `genlayer staking validator-deposit <VALIDATOR_WALLET> --amount ... --account owner`.

## Module 2

1. `ufw allow OpenSSH`. Without it, enabling the firewall drops your own SSH connection and locks you out (the provider's web console is then the way back in).
2. The **webdriver** container (headless Chrome that GenVM uses to read the web). The kit publishes it on `127.0.0.1:4444` only.
3. **The docs' 128 GB.** The docs set the requirement and say the figure is conservative because memory demand is not yet known; the kit's 16 GB is what fit our disks. GenVM's manager also counts free swap when it decides how many executions to admit.

## Module 3

1. The **keystore file** and **its password**. There is no seed phrase. Lose either one and the wallet, and anything only it controls, is gone.
2. **`operator`**, because the account created last becomes active. So add `--account owner` to every command the owner should sign.
3. So that one leak (a stolen laptop, a cloud folder) doesn't give away both halves. Someone with the file but not the password, or the other way round, has nothing.

## Module 4

1. **No `--force` in epoch 0**: the minimum isn't enforced and the CLI only prints a note. **No, you won't be selected** while your self-stake is below 42,000 GEN: when the network leaves epoch 0, only validators at or above the minimum join the active set.
2. Because **no validator is active until epoch 0 ends**. Epoch 0 deposits count immediately, but selection starts only after the network moves on.
3. A **locked owner keystore** with an interactive password prompt that your terminal never passes through. Pass the password with `--password "$(cat /root/owner-password.txt)"` from a root-only file (mode 600), then delete the file.

## Module 5

1. `setup.py` writes the absolute path of the folder it runs in into the GenVM binaries (when it has to patch them). Run through the `current` symlink, or move the tree later, and that path no longer matches where the loader really is, so the node stops with "genvm interpreter path is stale".
2. `apt-get install -y patchelf` and run the setup again; or install musl (`apt-get install -y musl`) so the default interpreter exists and nothing needs patching.
3. `consensus.consensusaddress` (Clarke's AddressManager) and the protocol manifest at `consensus.manifestpath` select Clarke; `consensus.genesis` goes with them. Chain id 4221 and the RPC URLs are shared with Bradbury, and `node.network: clarke` is only a label for logs and metrics.

## Module 6

1. **Your own Conduit API key.** It goes in `/opt/genlayer/node.env` as `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY` (with `bash /root/setkey.sh`), and `config.yaml` needs `rollup.provider: conduit`.
2. The docs say never to: `config.yaml` is a file you copy, share and paste into support channels, and URLs end up in logs. The node sends the key in a header (`X-AccessKey`) from the environment.
3. **No.** It only proves a variable name is set. `./bin/genlayernode doctor`, run with the same environment as the node, makes a live call to each enabled provider.

## Module 7

1. Any two of: a **hung webdriver** (`WEBDRIVER_UNAVAILABLE`), a **missing LLM key** ("GenVM internal error"), a **401** from the chain WebSocket, **metrics blocked** from monitoring. The service is "running" in all of them.
2. The **owner** wallet. In the Portal, Manage wallets → Add wallet, then sign with the owner (for a CLI owner, import `owner.json` into MetaMask first).
3. A **comma-separated list** of addresses. Each one can be a validator wallet, or that validator's owner or operator; matching rows are pinned to the top and tagged "watching".

## Module 8

1. `unless-stopped` only reacts when a container **exits**. A hung browser leaves the container running but unhealthy. The kit's **watchdog** cron job restarts it when Docker reports it `unhealthy` or missing.
2. **ufw**, which allows only SSH, drops the Alloy container's connection to `host.docker.internal:9153`. Fix: `ufw allow from 172.16.0.0/12 to any port 9153 proto tcp`.
3. **None of the on-server alerts**: the monitor runs on the dead server. Add an outside check, such as the team's `/status` command in your support group, or keep an eye on the dashboard.
