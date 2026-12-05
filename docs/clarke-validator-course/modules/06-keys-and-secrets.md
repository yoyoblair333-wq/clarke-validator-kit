# Module 6. Keys and secrets

**Time box: 25 minutes.**

## Goal

The node has its three secrets (the Conduit RPC key, an LLM provider key and the node keystore password) in `/opt/genlayer/node.env`, root-only, typed with hidden input. The operator key is imported into the node. Your keystores and passwords are backed up off the server, and you know what to do if a key leaks.

## Why it matters

Two failures in the troubleshooting page come from missing secrets, and neither error message says "secret missing":

- **401 Unauthorized from `rpc.testnet-chain.genlayer.com`** (entry 4). The CLI talks to the chain over plain HTTP without a key, so the RPC looks fine. The node's WebSocket connection needs your own Conduit key and gets a 401 without one.
- **"GenVM internal error"** with no LLM key. Intelligent Contracts ask validators to run LLM prompts. Without a provider key the node can't.

## Steps

1. **Get the keys.**
   - Conduit: create an API key at app.conduit.xyz (the docs link `app.conduit.xyz/rpc-keys`; in my account it sat under Nodes). Clarke uses the same WebSocket endpoint as Bradbury, so it needs this key.
   - LLM: a key from any provider the docs list (OpenRouter, Heurist, OpenAI, Gemini, xAI, Comput3, io.net, Morpheus, LibertAI and others). I use OpenRouter. The kit's `setllm.sh` writes `OPENROUTERKEY`; for another provider, use the variable name the setup guide gives for it.

2. **Save them with the kit's helpers.** Each one hides what you type, writes to `/opt/genlayer/node.env` with mode 600, and never prints the value:

   ```bash
   bash /root/setkey.sh
   bash /root/setllm.sh
   bash /root/setnodepass.sh
   ```

   `setkey.sh` stores the Conduit key as `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY`. The docs are firm: **never put the key in the RPC URLs or anywhere in `config.yaml`**. `setnodepass.sh` sets `GENLAYERNODE_PASSWORD`, a new password for the node's own keystore.

3. **Import the operator key** into the node:

   ```bash
   bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
   ```

   It asks for the operator keystore password you chose in module 3, with hidden input. If you made your wallets on your own computer, `scp` only `operator.json` to the server first. Two honest notes: the helper passes that password to `genlayernode account import` as an argument, so it is visible in the process list for the second the import runs (fine on a server only you use). The docs also describe a second way, copying the encrypted file into `data/node/keystore/` with `install -m 600`, which avoids that.

4. **Check what you can without revealing anything.** These print counts and permissions, never values:

   ```bash
   stat -c '%a %U %n' /opt/genlayer/node.env
   grep -c -E '^(GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY|OPENROUTERKEY|GENLAYERNODE_PASSWORD)=.' /opt/genlayer/node.env
   ```

   Expected: `600 root /opt/genlayer/node.env` and `3`.

5. **Test the LLM key for real.** glv-doctor can only see that a key **name** is set. The node's own doctor makes a live call to each enabled provider (it costs a tiny amount of credit). Run it in a subshell so the secrets don't stay in your login shell:

   ```bash
   ( cd /opt/genlayer/current && set -a && . /opt/genlayer/node.env && set +a && ./bin/genlayernode doctor )
   ```

6. **If a key leaks** (a screenshot, a pasted log): create a new key, run the matching helper again, and the helper restarts the node for you if it is running. Then revoke the old key at the provider.

7. **Back up again.** After the import, the node has its own copy of the operator key, encrypted with the node password. Your off-server backup from module 3 (both keystores plus both passwords, stored apart) is still the thing that saves you. Add the node password to your password manager now.

## Exercise

**Find every secret on this server without printing one.** List where each of the five secrets lives (Conduit key, LLM key, node password, owner keystore and its password, operator keystore and its password) and show its permissions with `stat -c '%a %U %n'`.

**Expected result:** `node.env` is `600 root`; `/root/.genlayer/keystores` is `700 root`; any password file you created in module 4 is `600 root` (or already deleted); the node's keystore folder under `/opt/genlayer/current/data/node/keystore` holds at least one file. You never ran `cat` on any of them.

## Self-check

```bash
sudo bash course-check.sh --module 6
```

Expected last line:

```text
=> Module 6: PASS
```

The secret checks come from glv-doctor (`secrets.file`, `llm.provider`, `secrets.names`), which counts names with `grep -c` and never sees a value. course-check adds: the node keystore folder is not empty, no key name appears in `config.yaml`, password files in `/root` are mode 600 or stricter.

## Quiz

1. The CLI reads the chain fine, but the node logs 401 Unauthorized. What is missing, and where does it go?
2. Why should you never put the Conduit key in the RPC URL in `config.yaml`?
3. glv-doctor says an LLM key name is set. Does that prove the key works? How do you test it?

Answers: [`../ANSWERS.md#module-6`](../ANSWERS.md#module-6).

Official reference: genlayer-docs `a171ba9`, `pages/validators/setup-guide.mdx`, "GenLayer Chain RPC access", "Import the Operator Key", "Backing Up Your Operator Key" and "Checking Your Configuration".
