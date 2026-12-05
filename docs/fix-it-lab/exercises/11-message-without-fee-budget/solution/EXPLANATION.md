# Exercise 11: A ping that is cancelled (explanation)

A write that emits messages (an `emit()` to another contract, or a child deployment) must be sent with a message fee budget for each message. The plain estimate allocates none, and the network then cancels the transaction even though the leader's execution succeeded. The simulation-based estimate (`estimate_transaction_fees_for_write` in genlayer-py, `estimateTransactionFeesForWrite` in genlayer-js) runs the call and allocates one budget per message. The docs page on messages (193 lines) never mentions a fee or a budget, which is why this catches people. Direct Mode has no fees at all; the lab's client copies what studionet did.

## Source

genlayer-docs `a171ba9`, `pages/developers/decentralized-applications/writing-data.mdx:28`:

> const estimate = await client.estimateTransactionFeesForWrite(write);

this repository, `docs/docs-contracts-deployed/README.md:52-53`:

> | F5 | B10 | `developers/intelligent-contracts/examples/snippets.mdx:25–68` (Factory) | `create_market` is **cancelled** (`CANCELED`, `max_recovery_cycles_exceeded`) although the leader succeeded (tx `0xbd159119…2f01e3`) | The write emits a message (the child deployment); the transaction was sent with a plain fee estimate, so its message fee budget was 0 | Code unchanged. The page gains a warning that a message-emitting write needs a message fee budget, estimated from a simulation (`estimate_transaction_fees_for_write` / `estimateTransactionFeesForWrite`, as `decentralized-applications/writing-data.mdx:13–45` already explains) | Read-only: the simulation-based estimate for this exact call asks for 1 message allocation with a 0.12 GEN budget; the plain estimate has 0; a non-emitting control (B14 `update_storage`) gets 0 ([data/fee_probe.json](data/fee_probe.json)). Not re-sent: budget |
> | F6 | B13 | `snippets.mdx:208–234` (Write to Another Contract) | `bump_untyped` cancelled the same way (tx `0x22a31ee0…088fb3`) | Same as F5 (an `emit` message) | Same warning in that section | Same probe as F5 |
