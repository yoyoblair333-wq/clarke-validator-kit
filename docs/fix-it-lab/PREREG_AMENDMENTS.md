# Amendments to PREREG.md

`PREREG.md` was committed in `498e4d66` (sha256 `bbbc1e0cf931bc00497f79fb4277a372bb0da68dc9daa53b971ec3f31c6a29de`)
and has not changed since. Changes to the plan are listed here. None changes a fault, a broken
file's mistake, a reference fix's idea or a prediction.

## A1. How the validator is run in fault 5 (made while building, before any hint)

PREREG section 2 said the test runs the captured validator with Direct Mode's own
`run_validator()`. That does not work for `gl.eq_principle.strict_eq`: its validator re-runs the
function through `gl.vm.spawn_sandbox` (genvm `v0.2.16`
`runners/genlayer-py-std/src/genlayer/gl/eq_principle.py:33-37`), and Direct Mode does not run
sandboxes (it answers a `Sandbox` request with nothing, genlayer-test 0.29.2 `gltest/direct/wasi_mock.py:165-171`), so
every validator would compare against nothing. The lab's `run_validator()` therefore does what the
strict_eq validator does, directly: re-run the leader's function inside a non-deterministic
context and compare the result with the leader's. Any other validator still goes through Direct
Mode's `run_validator()`.

## A2. The recipient of the message in fault 11 (made while building, before any hint)

The plan had the message's recipient (a counter contract) deployed in the same Direct Mode test.
The SDK allows one contract class per process (`only one contract is allowed`,
genvm `v0.2.16` `runners/genlayer-py-std/src/genlayer/gl/genvm_contracts.py:460-464`), and Direct Mode gives all
contracts in a test the same storage root. So the recipient is an address only: the lab client
records each message the network would deliver, and the test checks that the `ping` write is
`ACCEPTED` and that one `bump` message was delivered to that address. The emitting contract is
now `contract.py` (was `notifier.py`) and gained a `ping_count()` view so the test can check that
its own write was kept.
