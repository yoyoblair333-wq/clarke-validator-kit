# Key compromise (operator or owner)

**Default severity:** SEV1

GenLayer separates the **owner** (the only address that can withdraw staked funds; keep it cold) from the **operator** (the hot key on the server that signs duties) and the **validator wallet** (the contract that is your validator) ([setup guide](https://docs.genlayer.com/validators/setup-guide)). Which key leaked decides everything that follows.

## Severity

| Situation | Severity |
|---|---|
| Operator keystore and its passphrase may have been copied (server breach, leaked backup) | SEV1 |
| Owner key or seed may be exposed | SEV1, highest priority: funds are at stake |
| Encrypted keystore exposed but passphrase is not | SEV2: rotate within the day |
| Any key printed in a log, ticket or chat | treat as exposed |

## Detection signals

- Activity you did not start: an operator transfer, deposits, exits or identity changes in `validator-info` or an explorer.
- Votes from your operator while your node was stopped, or a second machine signing (a second signer is also what fencing in the failover kit prevents).
- Unknown SSH logins (`last`, `journalctl -u ssh`), new authorized keys, unexpected processes.
- A backup, screenshot or log containing key material found somewhere it should not be.

## First 5 minutes

1. Acknowledge. Decide **operator or owner**. If unsure, treat it as both.
2. **Operator:** if the server itself is compromised, isolate it (cloud firewall or console power-off). A stopped node misses duties; a compromised one can sign anything. Missed duties are recoverable.
3. **Owner:** from a clean machine, check `genlayer staking validator-info <wallet>` for exits or operator transfers you did not make. Contact the GenLayer team immediately with the wallet address and times.
4. Do not reuse anything from the suspect machine (keys, passphrases, SSH keys) on the clean path.
5. Post a short private note to the team, then a public status if delegators are affected.

## Mitigation

**Operator key.** Rotate it from the owner wallet. Since genlayer CLI 0.40.3 this is two on-chain steps: the owner initiates a transfer with a possession proof signed by the new key, then the transfer is completed after the wallet's operator-transfer delay. [glv-rotate](../../glv-rotate/README.md) walks it with a dry run (`glv-rotate plan`), confirmations and host-side rollback. Build the new node on a clean server if the old one was breached. Never start the old and new node with the same key.

**Owner key.** Act from a clean machine only. Ask the GenLayer team what protections apply to your deployment before you move stake: exits enter a 7-epoch unbonding by current defaults, and whether an owner can be rotated in place is not documented today ([quantum-exposure study](../../../research/quantum-exposure/README.md), recommendation 2). Revoke anything else that key can sign for.

**Secrets around the keys.** Rotate the node password (`setnodepass.sh`), the RPC key (`setkey.sh`), LLM keys (`setllm.sh`), SSH keys and the ntfy topic. Each LLM key change needs a full node restart.

## Rollback

`glv-rotate rollback` undoes the host-side steps of an unfinished rotation. On-chain steps are not undone; an initiated transfer can be cancelled before completion. Record every step with its time.

## Comms template

```
[SEV1] <moniker>: possible exposure of our <operator/owner> key detected <HH:MM UTC>.
Impact: <validator offline while we rotate / no impact on delegated stake known>.
Action: node isolated, rotation in progress, GenLayer team informed. Next update <HH:MM UTC>.
```

Never include key material, passphrases, file paths of backups or the server address in a comms message.

## Drill

`tt-key-compromise` (tabletop), and `glv-rotate plan` once per quarter (changes nothing).

## Prevent it

Owner key never on the server (gate 2 checks keystore **names**, never contents). Operator keystore mode 600, backed up encrypted in two places, passphrase stored apart, restore tested.

## Related

[glv-rotate](../../glv-rotate/README.md) · [OPERATIONS.md section 5](../../../docs/OPERATIONS.md#5-rotating-keys-and-secrets) · [failover](../../../failover/README.md) · [unstaking docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/unstaking)
