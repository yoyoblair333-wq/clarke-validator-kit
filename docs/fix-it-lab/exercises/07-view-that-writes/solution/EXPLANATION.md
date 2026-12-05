# Exercise 07: A ticket machine that always prints ticket 1 (explanation)

Views run as read-only calls, and their storage writes are discarded, so the counter never moves. Nothing warns you: the method runs and even returns the incremented value. Direct Mode keeps the write, so a plain Direct Mode test passes. On studionet the same contract returned 1 on every read (kit `research/direct-mode-fidelity`, case DISP03, deploy tx `0x5835923c8ea27b486c4bc9a6201b6f1293f1c28534cd959f35479def341a40ab`). The lab's rule R3 throws the view's writes away, as Studio does.

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/first-contract.mdx:34`:

> Furthermore, public methods must be decorated with either `@gl.public.view` for read-only methods or `@gl.public.write` (or `@gl.public.write.payable`) for methods that modify storage. Constructor (`__init__`) must be private (not decorated)

genlayer-studio `41c7366`, `backend/node/genvm/base.py:636-637`:

>         if not getattr(state, "readonly", False):
>             apply_storage_changes(res.result_storage_deltas, state)
