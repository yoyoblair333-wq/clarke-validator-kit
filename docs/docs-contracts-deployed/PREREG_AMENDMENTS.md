# Amendments to PREREG.md

## Amendment 1 (5 Dec 2026, before any studionet transaction)

Two harness bugs found in the first Direct Mode run (kept as `data/direct_attempt1.jsonl`), and
one operational change. No rule, prediction, argument or expectation in `prereg/cases.json` changes.

1. **Direct Mode sender format.** `gltest.direct.loader.create_address()` returns 20 raw bytes, not
   an `Address`. The harness substituted `str(bytes)` for `"$SENDER"`, which broke every step that
   passes or compares the sender (B15, B38, B45, B46). Fixed in `scripts/direct_block.py`: the
   sender is now the EIP-55 hex of those bytes. Studionet is not affected (it uses the account's
   checksummed address).
2. **`len` on bytes.** The value normal form writes bytes as `{"$hex": …}`, so `len` counted one dict
   key. `judge()` now counts bytes for a `{"$hex"}` value (B39 `get_address_bytes`, length 20).
   `verify.py` implements the same rule.
3. **Operational:** `scripts/run_lint.py` is now resumable and runs 4 linter processes in parallel
   (one `genvm-lint check` takes ~10 s; the serial run would not finish in one session). Outputs
   are identical per file; records already written are kept.

Direct Mode was re-run in full after the fix (`data/direct.jsonl`).

## Amendment 2 (5 Dec 2026, during the studionet run, after 26 transactions; before B14)

**What happened.** The helper for B12/B13 (`helpers/counter_token.py`) failed to deploy:
`FINISHED_WITH_ERROR`, leader result `invalid_contract runner malformed`
(tx `0x91def47e9564ff9f7321e357efbbdd4dec67d7266426751f5043557346fa9fe0`). Its comment lines sat
directly under the `Depends` header, and GenVM reads every leading `#` line as runner JSON
(the same mechanism as `tools/glsourcify` README, finding 4). Both linters pass that file.
B12 was then deployed against the broken helper; `record_balance` ended `LEADER_TIMEOUT`
(leader ran 600 s) and its `get_balance` read timed out at the gateway (HTTP 524). B13 was deployed
and its write sent before the run was stopped. The run was stopped by hand to save budget.

**Changes (no expectation, argument or rule for any block changes):**

1. **B12/B13 first attempt is void** (a harness defect, not a docs result). It stays in
   `data/studionet.jsonl` and is reported, but the B12/B13 outcomes come from a re-run
   (`--set rerun`, log `data/studionet_rerun.jsonl`): `helpers/counter_token_v2.py` (comments moved
   below the import; lint-clean), then B12 and B13 with the same steps and the pre-registered
   protocol (one generic fee estimate). Cost: 5 transactions.
2. **Message fees.** B10's `create_market` (which deploys a child with `on="accepted"`) ended
   `CANCELED`, `NO_MAJORITY`, `consensus_data.error = max_recovery_cycles_exceeded`, although the
   leader returned `SUCCESS`; the transaction's fee record shows `message_fee_budget = 0` and
   `max_messages_per_tx = 0` while the leader emitted one message. The pre-registered outcome stays
   `NO_CONSENSUS`. For the **corrections** run only, the writes of the two message-emitting
   blocks (B10, B13) are sent with genlayer-py's `estimate_transaction_fees_for_write` (the
   simulation-based estimate the docs recommend in
   `pages/developers/decentralized-applications/writing-data.mdx:13-45`); the block code is unchanged.
   If they then work, the cause is the missing message budget, and the docs fix is a pointer on
   the snippet page, not a code change.
3. **Post-hoc probe (labelled post-hoc everywhere):** the patched linter reports `E105 No contract
   class found` for every block whose class is named `Contract` (B19–B23, B28, B31, B36, B37) and
   `E106 __init__ is absent` for classes without `__init__`. B31 (complete, class `Contract`) on
   studionet tests the first. If budget remains after the corrections, one probe deploys fragment
   B20 under W2 exactly as linted (class `Contract`, no `__init__`) and calls `set_data(5, "Ada")`
   (`--set probes`, log `data/studionet_probes.jsonl`). At most 2 transactions.
4. **Remaining-budget order** (55 total): finish the main run (≤ 20) → re-run (5) → corrections in
   section-8 order → probe.
5. Runner: `run_studionet.py` gains the `rerun`, `corrections` (with the per-write fee mode for B10
   and B13) and `probes` sets; it stops a set if its helper fails, and does not poll a failed helper.
