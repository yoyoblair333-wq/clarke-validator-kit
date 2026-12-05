# Exercise 10: A tip jar that refuses tips (explanation)

A call that carries value is refused unless the method is marked `@gl.public.write.payable`; the refusal happens before your code runs, so the tip is never counted. Direct Mode accepts the value anyway, so a plain Direct Mode test passes. On studionet the same call was refused (kit `research/direct-mode-fidelity`, case DISP02, tx `0x1ad8c6a051b5598945143e0d8d0afb29ca2d36ac02c64cbd36c471021d1353f4`).

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/features/value-transfers.mdx:16`:

> Mark a method as payable with `@gl.public.write.payable` to accept GEN:

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/features/value-transfers.mdx:25`:

>     @gl.public.write.payable

genvm `v0.2.16` (`387e1a66`), `runners/genlayer-py-std/src/_genlayer_runner.py:92-93`:

> 		if ctx.msg['value'] > 0 and not getattr(meth, _get_schema.PAYABLE_ATTR, False):
> 			return f'called non-payable method `{meth} with non-zero value`'
