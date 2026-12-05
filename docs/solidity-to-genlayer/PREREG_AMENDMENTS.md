# Amendments to the pre-registration

## A1 (after the first Direct Mode run, before any studionet request)

The first Direct Mode run (8 failed, 26 passed, 4 xfailed) exposed three faults in my own code.
None of them changed a prediction or a check in `prereg.json`.

1. **`contracts/env.py` did not load.** I declared the events as
   `def __init__(self, from_, to, /, amount: u256)`. The std library refuses a parameter after
   `/` that is not `**blob` ("specify `/` after indexed fields",
   genvm `387e1a66` `runners/genlayer-py-std/src/genlayer/py/_internal/event.py:68-69`); non-indexed
   fields must be collected by `**blob` (same file, lines 14-18 and 70-71). Both event classes now
   use `/, **blob`. The call sites already passed `amount=` as a keyword and did not change.
   This is itself a difference from Solidity, and the guide's pattern 10 states it.
2. **Test addresses were made too early.** The `addrs` fixture called `create_address` before
   any deploy had put the pinned SDK on `sys.path`, so it returned `bytes` instead of an
   `Address`. The fixture now makes each address on first use, after the deploy, and asserts its
   type.
3. **genlayer-test wraps load errors.** A `TypeError` raised while the contract module loads
   reaches the test as `ImportError("Failed to load contract: ...")`. The `int`-field test now
   checks the wrapped exception (`__cause__`), which is the std library's `TypeError`.

Also added before the studionet run: `test_sdk_files_are_the_pinned_std`, which records the
sha256 of every std file Direct Mode loaded, and `tests/std_identity.py`, which compares them
with genvm tag v0.2.16. Result: 43 of 43 identical.

Second Direct Mode run: 35 passed, 4 xfailed (the 4 negative controls), 0 failed.
Solidity: 8 of 8 files compile, the negative control is refused, 16 of 16 forge tests pass.

## A2 (during the studionet run, after step `d.register_with_value`)

genlayer-py 0.19.2 keeps only the code and message of a JSON-RPC error
(`genlayer_py/provider/provider.py:51-56`), so every failed read was logged as
`gen_call failed (code=-32000): execution failed`, without GenVM's reason. The `read_err` checks
of C01, C09, C13 and C18 need that reason. Change: the runner now keeps the whole error object, and
`--reread-errors` repeats each failed read once (reads are free and change nothing), logging it as
event `reread`. A `read_err` check uses the first record's error text plus the reread's error
object. No check or prediction changed.

## A3 (during the studionet run, after step `d.withdraw`)

Transaction `d.withdraw` (`0xbea5330d…`) ended `CANCELED`: the leader returned successfully and
queued the 400-unit transfer, three of five validators finished, and studionet recorded
`consensus_data.error = "max_recovery_cycles_exceeded"`. Studionet canceled it; the contract did
not fail. Change: a transaction the network cancels is sent once more under `<id>.retry`, at most
twice in the whole run (27 transactions at most). Checks on a step use the retry's record when the
first attempt was canceled, and the canceled attempt is reported. No check or prediction changed.
The runner also now waits for "decided" before "finalized", because genlayer-py's finalization
wait raises on a canceled transaction instead of returning it.

## A4 (during the studionet run, after `d.withdraw.retry`)

The retry of `d.withdraw` (`0x8da6ec99…`) was canceled too: in both attempts the leader returned
successfully and queued the 400-unit transfer, and studionet canceled the transaction. The cause
is in my contract. `dispatch.py` paid the caller with `gl.get_contract_at(who).emit_transfer(...)`,
which posts an internal (contract-to-contract) message, but the caller is an account. The docs say
a payment to an account is an external message sent through an EVM contract interface
(genlayer-docs `a171ba9` `pages/developers/intelligent-contracts/features/value-transfers.mdx:63-86`);
in the std library that is `EthSend` (genvm `387e1a66` `genlayer/gl/_internal/eth.py:55-62`),
while `get_contract_at(...).emit_transfer` is `PostMessage` (`genlayer/gl/genvm_contracts.py:85-106,192-195`).
The std library does not check which kind of address it is given.

Change: a new contract `contracts/vault.py` does the same deposit and withdrawal with
`@gl.evm.contract_interface`, run as steps `w.deploy`, `w.deposit`, `w.withdraw` and its reads.
That adds 3 transactions (with the retry: 28 planned, 30 at most). C20's checks are judged on the
`w.*` steps instead of the `d.*` steps (same checks, same predicted values). The two canceled
`d.withdraw` attempts stay in the log and the guide reports them as a trap, with the cause stated
as inferred from the docs, not proven.

## A5 (during the studionet run, after step `e.state2`, before any `Address` argument was sent in a transaction)

The runner passed addresses as hex strings. genlayer-py encodes a Python `str` as a calldata
string, and the bootloader passes decoded arguments to the method without checking them against
the annotations (genvm `387e1a66` `runners/genlayer-py-std/src/_genlayer_runner.py:169-172`), so
a method declared `who: Address` received a `str`. Three reads were affected: `sb.missing_key`,
`sb.missing_key_get` and `d.deposit_left` (the last one failed). No transaction had sent an
address yet; I stopped the run before `v.send` and `cr.deploy`.

Change: `$addr:NAME`, `$me_addr` and `$fresh` now pass a genlayer-py `CalldataAddress`, and the
three reads are repeated with real addresses as `sb.missing_key.addr`, `sb.missing_key_get.addr`
and `d.deposit_left.addr` (reads are free). C02's checks are judged on the `.addr` steps. `$me`
stays a `str` on purpose for `is_owner_by_string` (pattern 11). The first three reads stay in the
log; that an `Address` parameter silently accepts a `str` is reported with pattern 21, as an
observation outside the frozen claims.

## A6 (during the studionet run, after `cr.poke_ok.retry`)

`cr.poke_ok` (`0x27aa471c…`) and its retry (`0x130ee36f…`) were canceled the same way as the two
`d.withdraw` attempts: the leader returned successfully with one queued message, no validator vote
was recorded, and the transaction ended `CANCELED`. This time the message went to a contract
(`Callee.hit`), as the docs describe, so **A4's explanation is incomplete**: on studionet today,
all four transactions that posted an internal message (`PostMessage`) were canceled, whatever the
recipient, while the payout through an EVM interface (`EthSend`, `w.withdraw`) and every
transaction without a message were accepted. Why studionet cancels them is not known from here.

Change: `cr.poke_fail` would post a third internal message and very likely be canceled too, so it
is skipped (recorded as `skipped` in the log) to keep within budget. C12 and C27 cannot be judged
on studionet; they are reported as "not observed (studionet canceled every internal-message
transaction)", their criteria fail, and they do not count for H1. The guide keeps their code and
cites the docs and std lines for the documented behaviour, labelled as not executed here.

## Data note (after judging; no check affected)

The saved transaction records and read errors included each validator's `node_config` (its model
and provider settings). No check reads them and they describe the validators rather than the
contracts, so `tests/strip_node_config.py` removed them from `data/receipts/` and
`data/studionet.jsonl` (41 records), and the runner now drops them when saving. The judge and
`verify.py` give the same verdicts before and after.
