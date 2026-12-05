# Module 3. CLI and wallets

**Time box: 25 minutes.**

## Goal

The GenLayer CLI (0.40.1 or later) is installed, you have an `owner` and an `operator` account, and both keystores and their passwords are backed up somewhere that is not the server.

## Why it matters

There is **no seed phrase**. A CLI wallet is an encrypted keystore file plus its password. Lose either one and the wallet is gone, together with the stake the owner controls. This is the only module where a mistake can cost you money rather than time.

## Steps

1. **Install Node.js** (the docs ask for v20 or higher, 22 on a fresh install), then the CLI, as the docs show:

   ```bash
   npm install -g genlayer@latest
   genlayer --version
   ```

   The docs ask for v0.40.1 or later. I checked this course against v0.40.3.

   **Where to run it.** The kit's path runs the CLI on the server as root, which is what I did and what the rest of the course assumes (`/root/.genlayer/keystores/`). The docs prefer the owner key never to touch the server. If you would rather do that, run this module on your own computer, and in module 5 copy only `operator.json` to the server.

2. **Create the two accounts:**

   ```bash
   genlayer account create --name owner
   genlayer account create --name operator
   genlayer account list
   ```

   Each one asks for a password. Use two different long passwords. **The account you create last becomes the active one**, so from now on always pass `--account owner` when the owner should sign.

3. **Write both addresses on your address card** from module 1.

4. **Back up both keystores and both passwords off the server.** From your own computer:

   ```bash
   scp -i ~/.ssh/clarke -r root@<SERVER_IP>:/root/.genlayer/keystores ./clarke-keystores-backup
   ```

   Put the passwords in a password manager, **not in the same place as the files**. Someone who finds one without the other has nothing.

5. **Fund the owner.** On Clarke, the team asked operators to join with a small stake first and then ask for a top-up in the validator support group. Module 4 covers this.

## Exercise

**Prove your backup is complete.** On the server and on your computer, compute the checksum of each keystore:

```bash
sha256sum /root/.genlayer/keystores/owner.json /root/.genlayer/keystores/operator.json
```

```bash
sha256sum ./clarke-keystores-backup/owner.json ./clarke-keystores-backup/operator.json
```

**Expected result:** the two lists show identical hashes, file by file. Then, without looking, tell someone (or write down) where each password lives. If you can't, the backup isn't finished.

## Self-check

```bash
sudo bash course-check.sh --module 3
```

Expected last line:

```text
=> Module 3: PASS
```

The check reads the CLI's version from its installed `package.json` and lists the keystore **file names**. It never opens a keystore. If `owner.json` is on the server you get a warning, not a failure: it is a reminder that an off-server copy is your only recovery.

## Quiz

1. What two things together are your wallet, and what happens if you lose one?
2. You created `owner` and then `operator`. Which account is active, and what do you add to every staking command because of that?
3. Why keep a password in a different place from its keystore file?

Answers: [`../ANSWERS.md#module-3`](../ANSWERS.md#module-3).

Official reference: genlayer-docs `a171ba9`, `pages/validators/setup-guide.mdx`, "Prerequisites"; CLI `v0.40.3`, `src/commands/account/index.ts`.
