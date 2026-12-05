# Module 4. Registration

**Time box: 25 minutes.**

## Goal

Your validator wallet exists on Clarke, with your operator attached, and you understand why it can show "joined" for a long time before it is ever selected: epoch 0, the small-stake join, and the 42,000 GEN activation minimum.

## Why it matters

Registration is the one step that creates something on chain you can't undo cheaply. It is also where two of the most common questions come from: "why is my stake not counted?" and "why am I not active?". Both have simple answers once you know how epoch 0 works.

## Steps

1. **Read the live numbers first.** Never trust a number in a guide over the chain:

   ```bash
   genlayer staking epoch-info --network testnet-clarke
   ```

   Look at `Current Epoch:` and `Validator Min Stake:`. In my FAQ (2 December 2026) Clarke was in epoch 0 with a validator minimum of 42,000 GEN and a delegator minimum of 42 GEN.

2. **Know the epoch 0 rules** (official page `validators/epoch-zero.mdx`):
   - In epoch 0 the minimum stake is **not enforced**: you can join with any non-zero amount, and the CLI does not ask for `--force`.
   - Deposits made in epoch 0 count **immediately**, but **no validator becomes active until epoch 0 ends**.
   - When the network moves on (to epoch 2 in effect), only validators **at or above the minimum** are selected. Below-minimum stake stays on chain with zero active weight until you top up.
   - After epoch 0, joining or depositing below the minimum needs `--force`, and the validator stays inactive until it reaches the minimum.

3. **Join with a small stake.** The Clarke team asked operators to join small, get the node running, then ask for a top-up in the validator support group. I joined with 50 GEN:

   ```bash
   genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> --account owner --network testnet-clarke
   ```

   **Write down the validator wallet address it prints.** Put it on your address card. Everything from module 5 on uses it.

4. **Top up to 42,000 GEN when the GEN arrives.** A top-up sent to your owner wallet is only a balance until you deposit it. Keep about 10 GEN in the owner wallet for fees:

   ```bash
   genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen --account owner --network testnet-clarke
   ```

5. **If the deposit silently does nothing**, or hangs at a password prompt that never takes your typing: the owner keystore is locked and some terminals never pass the interactive prompt through. This is entry 5 of the kit's troubleshooting page. Pass the password from a root-only file, so it never appears on screen or in your shell history:

   ```bash
   genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
   ```

   Make that file with `chmod 600`, and delete it when you are done. The password still sits in the command's arguments while it runs, so do this on a server only you use. Over SSH from Windows PowerShell, wrap the remote command in single quotes (module 6 and lab drill 6 explain why).

6. **Optional: publish an identity.** Dashboards show a bare address until you do. `set-identity` **replaces the whole profile**: any field you leave out is cleared.

   ```bash
   genlayer staking set-identity <VALIDATOR_WALLET> --moniker "Your Name" --website "https://example.com" --description "What you offer delegators" --account owner --network testnet-clarke
   ```

## Exercise

**Read your validator from the chain and explain every number.**

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

**Expected result:** under "Addresses", `Validator:` is your validator wallet, `Owner:` is your owner and `Operator:` is your operator. Under "Stake", `Self (vStake):` is what you joined with plus what you deposited. Under "Status", `Banned:` says `Not banned`. In epoch 0 the last line says either that the minimum is not enforced yet (below 42,000) or that your self-stake meets the minimum and no validator is active until epoch 0 ends. Write one sentence per section explaining it in your own words.

## Self-check

```bash
sudo bash course-check.sh --module 4
```

Expected last line:

```text
=> Module 4: PASS
```

This is the only module that reads the chain. It runs `genlayer staking validator-info --json` once, with a temporary `HOME` folder that is deleted at the end (the CLI creates and changes permissions on `~/.genlayer` every time it starts). Self-stake below 42,000 is a warning, not a failure. With `--offline` this module prints `SKIP`.

## Quiz

1. You joined with 50 GEN in epoch 0. Did you need `--force`, and will you be selected when the network leaves epoch 0?
2. You deposited 42,000 GEN in epoch 0. Why does `validator-info` still not show you as active?
3. `validator-deposit` returns to the prompt and nothing changes on chain. What is the likely cause, and what is the fix?

Answers: [`../ANSWERS.md#module-4`](../ANSWERS.md#module-4).

Official reference: genlayer-docs `a171ba9`, `pages/validators/epoch-zero.mdx` and `pages/validators/setup-guide.mdx`, "Managing Your Validator"; CLI `v0.40.3`, `src/commands/staking/index.ts` and `src/lib/actions/BaseAction.ts` (`assertOrWarnSelfStakeMinimum`).
