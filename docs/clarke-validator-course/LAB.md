# Break-and-fix lab

**About 45 minutes. Optional, after module 8.**

Every drill here is one of the real failures in the kit's [`docs/TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), plus one for alerts. For each one you **break** it on purpose, **read** the symptom, **fix** it, and **confirm** with `course-check.sh`.

## Rules for every drill

- **Do the lab while your validator is not yet active** (Clarke epoch 0, or self-stake below the minimum). Then no consensus round can be affected. If your validator is active, skip drills 3, 7 and 8.
- **No drill touches a key, a keystore, a password or your stake.** Drills that would have to (a real 401, a real locked keystore) are "spot-it" drills: you learn the symptom without causing it.
- **One drill at a time.** Run `sudo bash course-check.sh` before you start. Every module should pass. After each break, exactly one module should fail (the one named in the drill). After each fix, all should pass again.
- Run everything as root on the server, from the folder where the kit is cloned.

| Drill | Troubleshooting entry | Kind | Module that flips |
|---|---|---|---|
| 1 | Stale GenVM interpreter path | break (on a copy) | 5 |
| 2 | patchelf not on PATH | break | 5 |
| 3 | Webdriver unavailable | break | 8 |
| 4 | 401 Unauthorized from the chain RPC | spot-it | 7 (only while the line is in the log) |
| 5 | `validator-deposit` silently does nothing | spot-it | none |
| 6 | Commands mangled by Windows PowerShell | on your own computer | none |
| 7 | Metrics not reaching monitoring | break | 8 |
| 8 | Node down, phone alert | break | 7 |

---

## Drill 1. Stale GenVM interpreter path

**Break.** Work on a copy of one GenVM binary, so the node never notices:

```bash
mkdir -p /root/drill
cp /opt/genlayer/current/opt/genvm/current/bin/genvm-modules /root/drill/genvm-modules
patchelf --print-interpreter /root/drill/genvm-modules
patchelf --set-interpreter /nonexistent/ld-musl-x86_64.so.1 /root/drill/genvm-modules
```

Write down the path the third line printed. That is the good interpreter.

**Read the symptom.**

```bash
/root/drill/genvm-modules --version
COURSE_GENVM_BIN=/root/drill/genvm-modules bash course-check.sh --module 5
```

The binary fails with `No such file or directory` (newer versions of bash say `cannot execute: required file not found`), even though the file is right there. That message is about the **interpreter**, not the file, and it is why this failure is so confusing. The node's version of the same problem is `genvm interpreter path is stale`. `course-check.sh --module 5` now prints `=> Module 5: FAIL`, with the interpreter line marked `[FAIL]`.

**Fix.** Put the good path back (replace `<GOOD_INTERPRETER>` with the path you wrote down):

```bash
patchelf --set-interpreter <GOOD_INTERPRETER> /root/drill/genvm-modules
```

On a real node the fix is to re-run the setup from the real folder (module 5, step 3).

**Confirm, then clean up.**

```bash
COURSE_GENVM_BIN=/root/drill/genvm-modules bash course-check.sh --module 5
rm -r /root/drill
```

Expected: `=> Module 5: PASS`.

## Drill 2. patchelf not on PATH

**Break.**

```bash
apt-get remove -y patchelf
```

**Read the symptom.** On a real install, GenVM's setup would now stop with `patchelf is not on PATH`.

```bash
bash course-check.sh --module 5
```

Expected: `=> Module 5: FAIL`, on the line about patchelf or the musl loader. If you installed musl, this drill shows nothing and the module still passes. That is the point: musl is the other fix.

**Fix and confirm.**

```bash
apt-get install -y patchelf
bash course-check.sh --module 5
```

Expected: `=> Module 5: PASS`.

## Drill 3. Webdriver unavailable

The real failure is a **hang**: the container keeps running, but the browser inside stops answering. Here you use a plain stop, which is easy to undo. To test the hang itself, use the kit's `tools/chaos` experiment `webdriver-hang`, which has its own safety guards.

**Break.**

```bash
docker stop genlayer-node-webdriver
```

**Read the symptom.**

```bash
docker ps -a
bash course-check.sh --module 8
```

The container shows as `Exited`. Contracts that read the web would now fail with `WEBDRIVER_UNAVAILABLE`. Module 8 prints `FAIL` on the webdriver line, which comes from glv-doctor.

**Watch the watchdog (optional).** Wait up to 10 minutes and run `journalctl -t gl-watchdog -n 5 --no-pager`. The watchdog was written for an `unhealthy` or missing container. Whether Docker reports a **stopped** container as one of those is an open question in `tools/chaos/README.md`, so don't be surprised if it does nothing here.

**Fix and confirm.**

```bash
docker start genlayer-node-webdriver
bash course-check.sh --module 8
```

Expected: `=> Module 8: PASS`. The container may show `health: starting` for a minute first.

## Drill 4. 401 Unauthorized (spot-it)

Causing a real 401 means removing your Conduit key. This lab never touches keys, so learn to spot it instead.

**Read.**

```bash
journalctl -u genlayer-node -n 300 --no-pager | grep -c '401 Unauthorized'
bash course-check.sh --module 7
```

Expected on a healthy node: `0`, and module 7 passes. If such lines appeared since the node last started, module 7 fails on the "known failure lines" check, and the fix is module 6, step 2: `bash /root/setkey.sh`, with `rollup.provider: conduit` in `config.yaml`. The helper restarts the node, so lines from before the fix no longer count.

**Explain to yourself** why `genlayer staking validator-info` keeps working at the same moment: the CLI uses plain HTTP, which works without a key; the node's WebSocket doesn't.

## Drill 5. `validator-deposit` silently does nothing (spot-it)

This one involves your owner key and your stake, so there is no break. Re-read module 4, step 5, and answer:

1. Where does the password come from in the fixed command, and who can read that file?
2. What would you do with that file after the deposit?
3. Why is the password still briefly visible in the process list, and why is that acceptable on your own server but not on a shared one?

## Drill 6. Commands mangled by Windows PowerShell

On your **own Windows computer**, in PowerShell, compare:

```powershell
ssh -i ~/.ssh/clarke root@<SERVER_IP> "echo $(hostname)"
ssh -i ~/.ssh/clarke root@<SERVER_IP> 'echo $(hostname)'
```

**Expected result:** the first prints your **PC's** name, because PowerShell expanded `$(hostname)` before SSH sent it. The second prints the **server's** name. For anything longer than one line, copy a script over with `scp` and run it with `bash` on the server. Nothing on the server changes in this drill.

## Drill 7. Metrics not reaching monitoring

Needs Alloy running (module 8, step 4). Without Alloy, glv-doctor can only warn, and this drill flips nothing.

**Break.** List the rules with numbers, then delete the one for port 9153 from `172.16.0.0/12` (ufw asks you to confirm):

```bash
ufw status numbered
ufw delete <N>
```

Replace `<N>` with that rule's number in the list.

**Read the symptom.**

```bash
bash course-check.sh --module 8
```

Expected: `=> Module 8: FAIL`, on the line "Metrics reach the monitoring container". Logs still flow, which is exactly why this failure stayed hidden on my nodes.

**Fix and confirm.**

```bash
ufw allow from 172.16.0.0/12 to any port 9153 proto tcp comment 'alloy metrics'
bash course-check.sh --module 8
```

Expected: `=> Module 8: PASS`.

## Drill 8. Node down, phone alert

This is module 8's exercise run as a drill, so you see the checker flip as well.

**Break.**

```bash
systemctl stop genlayer-node
bash course-check.sh --module 7
```

Expected: `=> Module 7: FAIL` on the node lines, and within about 5 minutes a "Clarke node down" push.

**Fix and confirm.**

```bash
systemctl start genlayer-node
bash course-check.sh --module 7
```

Give it a minute or two to answer on its RPC, then expect `=> Module 7: PASS`, and an "UP" push within about 5 minutes.

---

When every drill is done, run the whole check once more:

```bash
sudo bash course-check.sh
```

Expected last lines:

```text
Summary: 8 of 8 modules pass (0 fail, 0 skipped).
Nothing on this server was changed.
```
