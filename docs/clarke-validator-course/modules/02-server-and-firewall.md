# Module 2. Server and firewall

**Time box: 30 minutes.**

## Goal

You have an Ubuntu 22.04 or 24.04 server with at least 8 vCPU and 16 GB RAM, you log in with an SSH key, and the firewall lets in SSH and nothing else. You can name the node's three ports and say why none of them is open to the internet.

## Why it matters

A validator is a long-running service holding a hot key. The node's admin, RPC and ops ports are for you and your monitoring, not for strangers. The kit keeps them on the server and opens only SSH. Getting this right now means you never have to think about it again, except once, in module 8, when the monitoring container needs to reach one port.

## Steps

1. **Pick a size.** The official requirements (`validators/system-requirements.mdx`) ask for 8 cores, 16 GB RAM, 128 GB SSD or NVMe disk excluding swap, AMD64 (ARM64 is not supported) and 64-bit Linux. My two nodes run on 8 vCPU / 16 GB machines without trouble. The docs also recommend 128 GB of swap as a conservative start; the kit adds 16 GB. If your disk allows more, follow the docs.

2. **Make an SSH key on your own computer** (this works in PowerShell on Windows too) and paste the `.pub` file into your provider's console when you create the server:

   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/clarke
   ```

3. **Log in as root:**

   ```bash
   ssh -i ~/.ssh/clarke root@<SERVER_IP>
   ```

4. **Confirm the basics** on the server:

   ```bash
   grep PRETTY_NAME /etc/os-release
   nproc
   free -g
   df -h /
   ```

5. **Know the ports.** The kit's `config.yaml` uses these, the same defaults as the docs:

   | Port | What | Who may reach it |
   |---|---|---|
   | 9151 | Node RPC | the server itself |
   | 9153 | Ops: `/health`, `/metrics` | the server itself, and in module 8 the monitoring container |
   | 9155 | Admin | the server itself |
   | 4444 | Webdriver (headless Chrome) | bound to `127.0.0.1` by the kit's `docker-compose.yaml` |

6. **The firewall.** `install.sh` in module 5 does this for you:

   ```bash
   ufw allow OpenSSH
   ufw --force enable
   ```

   If you want it now, run those two lines yourself. Run `ufw allow OpenSSH` first, or you lock yourself out. If that happens anyway, your provider's web console logs you in without SSH (on Hetzner: project, server, Console).

## Exercise

**Prove that only SSH is open.** On the server:

```bash
ufw status verbose
ss -ltn
```

**Expected result:** `ufw status verbose` says `Status: active` and `Default: deny (incoming)`, with an `ALLOW IN` rule for `22/tcp (OpenSSH)` and nothing else (until module 8). After module 5, `ss -ltn` shows 4444 only on `127.0.0.1`. Ports 9151, 9153 and 9155 may listen on all addresses, but ufw drops outside traffic to them.

## Self-check

```bash
sudo bash course-check.sh --module 2
```

Expected last line:

```text
=> Module 2: PASS
```

The hardware lines come from glv-doctor (`host.os`, `host.cpu`, `host.ram`, `host.swap`, `host.disk`, `net.exposure`). A smaller machine shows warnings, not failures; the module still passes.

## Quiz

1. Which command must come before `ufw --force enable`, and why?
2. Port 4444 belongs to which component, and on which address does the kit bind it?
3. The docs recommend 128 GB of swap and the kit creates 16 GB. Which do you follow if your disk has room, and why?

Answers: [`../ANSWERS.md#module-2`](../ANSWERS.md#module-2).

Official reference: genlayer-docs `a171ba9`, `pages/validators/system-requirements.mdx` and `pages/validators/setup-guide.mdx`, "System Requirements".
