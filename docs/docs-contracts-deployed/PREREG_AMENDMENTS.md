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
