# Module 5. Install with the kit

**Time box: 40 minutes.** Most of it is waiting for downloads.

## Goal

The node release is downloaded, checksum-verified and unpacked under `/opt/genlayer/<version>`, GenVM's setup has run from the real versioned folder, the Clarke `config.yaml` is written, the webdriver container is up and the systemd service is installed. You know what each of those eight steps did and which two of them caused real failures before the kit existed.

## Why it matters

Two of the six failures in the kit's troubleshooting page happen here: the **stale GenVM interpreter path** and **patchelf not on PATH**. Both stop the node before it does anything useful, and both have error messages that point you in the wrong direction. Knowing why they happen turns a lost evening into a two-minute fix.

## Steps

1. **Get the kit and run the installer** with the two addresses from module 4:

   ```bash
   git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
   cd clarke-validator-kit
   sudo bash install.sh <VALIDATOR_WALLET> <OPERATOR_ADDRESS>
   ```

   An optional third argument picks the node version; the default is `v0.6.1`, the minimum the docs give for Clarke. The full log goes to `/var/log/clarke-validator-kit.log`.

2. **Follow the eight steps as they scroll past.** This is what each one does:

   | Step | What happens | Why |
   |---|---|---|
   | 1/8 | Installs Docker, `python3-yaml`, `patchelf`, `ufw`, `curl`, `jq` | **patchelf**: Ubuntu cloud images don't ship it, and GenVM's setup needs it when the musl loader is missing |
   | 2/8 | 16 GB swap, firewall with SSH only | Module 2 |
   | 3/8 | Downloads the release and checks it against the published `SHA256SUMS` | Stops if the checksum fails |
   | 4/8 | Runs GenVM's `setup.py` from `/opt/genlayer/<version>`, **not** through the `current` symlink | Avoids the stale interpreter path |
   | 5/8 | Downloads the Clarke protocol manifest and writes `config.yaml` with your two addresses | Chain id 4221, `provider: conduit`, `network: clarke` |
   | 6/8 | Starts the webdriver container, installs and enables `genlayer-node.service` | Starts on boot, restarts on crash |
   | 7/8 | Installs the helper scripts in `/root/` and two cron jobs (watchdog, monitor) | Modules 6 and 8 |
   | 8/8 | Prints the next steps | Module 6 |

3. **Understand the stale path error** (troubleshooting entry 1). GenVM's binaries carry the path of their ELF interpreter (the loader the kernel starts them with). When the host has no musl loader at `/lib/ld-musl-x86_64.so.1`, `setup.py` rewrites that path to the musl loader bundled in the release, using `patchelf`. The path it writes is the folder you ran it from. Run it somewhere else, or move the tree afterwards, and the path points at nothing. The node then exits with:

   ```text
   genvm interpreter path is stale (PT_INTERP=/lib/ld-musl-x86_64.so.1 does not exist - was the genvm tree moved after setup?)
   ```

   The fix is to run the setup again from the real folder, then restart:

   ```bash
   cd /opt/genlayer/v0.6.1
   python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
   systemctl restart genlayer-node
   ```

4. **Understand the patchelf error** (troubleshooting entry 2). If `patchelf` is missing, the setup stops with `patchelf is not on PATH`. Install it and run the setup again from step 3:

   ```bash
   apt-get install -y patchelf
   ```

   The docs (`validators/system-requirements.mdx`) offer the other way round as well: install musl (`apt-get install -y musl`), so the default interpreter exists and nothing needs patching.

5. **Look at what was written:**

   ```bash
   readlink -f /opt/genlayer/current
   grep -E 'provider|chainid|network|mode' /opt/genlayer/current/configs/node/config.yaml
   systemctl is-enabled genlayer-node
   ```

   Don't start the node yet. It has no keys. That is module 6.

## Exercise

**Find the interpreter your GenVM binary will ask for, and prove it exists.**

```bash
patchelf --print-interpreter /opt/genlayer/current/opt/genvm/current/bin/genvm-modules
```

Then run `ls -l` on the path it printed.

**Expected result:** a path that exists: either `/lib/ld-musl-x86_64.so.1` (if musl is installed) or a loader inside `/opt/genlayer/v0.6.1/...`. If it shows a path under `/opt/genlayer/current/...`, it works today but goes through the symlink. Re-run the setup from the real folder, as in step 3.

## Self-check

```bash
sudo bash course-check.sh --module 5
```

Expected last line:

```text
=> Module 5: PASS
```

The interpreter check reads the binary's ELF header with Python; it does not run the binary.

## Quiz

1. Why must GenVM's `setup.py` run from `/opt/genlayer/v0.6.1` and not from `/opt/genlayer/current`?
2. The setup fails with "patchelf is not on PATH". Name two ways to fix it.
3. Which three values in `config.yaml` make this a Clarke validator rather than some other node on chain 4221?

Answers: [`../ANSWERS.md#module-5`](../ANSWERS.md#module-5).

Official reference: genlayer-docs `a171ba9`, `pages/validators/setup-guide.mdx`, "Run the GenVM setup" and "Testnet Clarke"; `pages/validators/system-requirements.mdx`, "musl libc".
