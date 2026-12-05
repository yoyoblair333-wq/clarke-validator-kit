# Exercise 12: A faucet whose cooldown never ends (explanation)

Inside a contract, `datetime.now()` is the transaction's time, not the wall clock; on GenLayer every node returns the same value. Direct Mode copies this by fixing the time when the test's VM is created, and `warp()` sets it. One more trap: `warp()` moves only `datetime.now()`. A contract that reads `time.time()` or `date.today()` keeps seeing the host clock in Direct Mode, so use `datetime.now(timezone.utc)` in contracts you want to test this way.

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/features/transaction-context.mdx:57`:

> The Python standard library's clock is wired to the transaction datetime — `datetime.now()`, `datetime.now(tz)`, and `time.time()` all return the same value across validators.

genlayer-test 0.29.2, package `gltest`, `direct/vm.py:164`:

>     _datetime: str = field(default_factory=_now_iso)

genlayer-test 0.29.2, package `gltest`, `direct/vm.py:240-242`:

>     def warp(self, timestamp: str) -> None:
>         """Set block timestamp (ISO format)."""
>         self._datetime = timestamp

this repository, `research/direct-mode-fidelity/README.md:58`:

> | R07 | `warp()` moves only `datetime.datetime.now()`; `time.time()`, `date.today()`, `utcnow()` stay on the host clock | All clocks follow the transaction time | TIME02–04 |
