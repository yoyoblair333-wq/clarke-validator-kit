# Launch-day runbook

The order of work for bringing one validator onto a new network (mainnet, or any fresh deployment), from a week out to the first full epoch. Each step says **who acts, what to run, and what "done" looks like**. The executable part is `glv_gameday.py launch`, which walks the eight gates below and records every result with a timestamp.

Read the network's own announcement first. Where it disagrees with this runbook (version, network name, minimum stake, endpoints), the announcement wins.

## The eight gates

| Gate | What it proves | Automatic checks come from | What you confirm |
|---|---|---|---|
| 1. Host hardening | the box is fit and closed | glv-doctor host and exposure checks; `sshd -T`; `ufw status verbose`; unattended-upgrades; fail2ban | console access and cloud 2FA |
| 2. Key handling | the right keys are in the right places | keystore **names** in `~/.genlayer/keystores` and the node keystore, their modes; config addresses; no key in RPC URLs | owner key cold, backups tested, one signer, rotation rehearsed |
| 3. Node install and version pin | you run exactly the build you meant to | the release link against `--pin`; the tarball against its SHA256SUMS line; glv-doctor version, process, sync; webdriver cap and policy | `genlayernode doctor` passes |
| 4. LLM configuration | the node can actually vote on LLM work | names-only key check against the backends the **active** config reads (the OPENAIKEY / OPENROUTERKEY trap); glv-llm-chain lint; journal signature counts; web module allow-list | provider credit and limits |
| 5. Provider diversity | one provider failing does not stop you | usable backends and hosts; per-request-type fallback | |
| 6. Monitoring | someone hears about trouble | glv-doctor alert, ops and metrics-path checks; monitoring-pack rules loaded; glv-autopilot running | a test alert reached a phone today |
| 7. Staking and join | the chain sees the validator you configured | genlayer CLI version; `validator-info --json` operator, ban state, self-stake; `epoch-info` epoch and minimum | identity complete; operator gas |
| 8. Go / no-go | the people side is ready | a drill record from the last 14 days | on-call named, rollback known, comms ready |

`python3 tools/gameday/glv_gameday.py gates` prints every check with its id.

**Verdict rules.** Any FAIL, any "no", or any unconfirmed blocker is **NO-GO**. Warnings, skipped checks and unconfirmed advisory items give **GO WITH RISKS**, listed by id so you can decide each one deliberately. Everything clear is **GO**. Exit codes are 0, 1 and 2, for scripts.

## Timeline

### T-7 days: build and rehearse

1. Provision the server to the [system requirements](https://docs.genlayer.com/validators/system-requirements). Install with the kit (`install.sh`) or the setup guide.
2. Create owner and operator in the CLI **on a machine that is not the server**. The owner key never goes to the server (setup guide).
3. Configure two LLM providers on **different hosts** (`tools/llm-chain`, `chain` and `lint`).
4. Load monitoring: the kit's phone alerts, then `tools/monitoring-pack`.
5. First walk, no confirmations yet: `sudo python3 tools/gameday/glv_gameday.py launch --network <net> --pin <version>`. Expect NO-GO; the list of blockers is your work list.
6. Run one tabletop with whoever will be on call: `glv_gameday.py drill run tt-llm-429-storm`. About 20 minutes.

### T-3 days: break it on purpose

1. Dry-run every technical drill: `glv_gameday.py drill run tech-webdriver-crash` (and the others in `drill list`). Each line tells you whether glv-chaos would allow a live run now.
2. While the validator is not yet in the selectable set, live runs carry no strike risk (glv-chaos's own guard says so). That is the cheapest time to run `--live` drills.
3. Rehearse the operator rotation without changing anything: `glv-rotate plan`.
4. Fix what the drills found; write the after-action reports (`*.aar.md` next to each record).

### T-1 day: freeze

1. Re-walk the gates. Confirm only what is true today:
   `glv_gameday.py launch --pin <version> --interactive`
2. Freeze unrelated changes for the 24 hours around launch.
3. Write the rollback line for the planned version into `/root/CHANGELOG`.
4. Post the planned-maintenance message (templates/comms.md) if you have delegators.

### T-2 hours: final gate

1. `glv_gameday.py launch --pin <version> --interactive`. The record is your evidence of what was checked and when.
2. **GO**: continue. **GO WITH RISKS**: each risk id gets an owner or an explicit "accepted". **NO-GO**: stop and fix; do not argue with the gate on launch day.
3. Open: provider console, a second SSH session, the playbook index (`glv_gameday.py playbooks`).

### T-0: join and start

1. Join or stake per the network's docs (the docs' wizard: `genlayer staking wizard --network <net>`; vesting-funded validators use `genlayer vesting validator`). Signed by the owner, from the owner's machine.
2. Start the node; watch `journalctl -u genlayer-node -f` until it syncs.
3. Re-run gate 7 to confirm the chain sees what you configured: `glv_gameday.py launch --gate staking --pin <version>`.

### T+1 hour

1. `glv_gameday.py launch --gate node --gate llm --gate monitoring --pin <version>`: synced, LLM backends answering, no `no valid backend detected` in the journal.
2. Post a short "live" update.

### T+24 hours and the first full epoch

1. Check `validator-info` for strikes and ban state at least once per epoch for the first few epochs.
2. Run the full walk again; keep the record.
3. Schedule the next drill (one tabletop per month, one technical drill per epoch is a sustainable rhythm).

## Epoch 0 note

If the network starts in epoch 0, the docs say the minimum stake is not enforced yet and stake moves are free; only validators at or above the minimum count once epoch 2 begins. Gate 7 reports below-minimum stake as a **warning** in epoch 0 and as a **failure** afterwards ([epoch zero](https://docs.genlayer.com/validators/epoch-zero)).
