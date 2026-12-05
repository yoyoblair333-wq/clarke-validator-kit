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
