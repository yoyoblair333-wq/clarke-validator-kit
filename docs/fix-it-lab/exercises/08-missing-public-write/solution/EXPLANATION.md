# Exercise 08: A pause button nobody can press (explanation)

GenVM only lets a transaction call a method marked with `@gl.public.view`, `@gl.public.write` or `@gl.public.write.payable`; anything else is refused before your code runs. The method is also missing from the contract's schema, so tools cannot see it. Direct Mode calls any method, so a plain Direct Mode test passes. On studionet the same call was refused (kit `research/direct-mode-fidelity`, case DISP01, tx `0x49b167448616f063989f04a3066a06b48236c732dbeaebd91a53bf6a54f60452`).

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/first-contract.mdx:34`:

> Furthermore, public methods must be decorated with either `@gl.public.view` for read-only methods or `@gl.public.write` (or `@gl.public.write.payable`) for methods that modify storage. Constructor (`__init__`) must be private (not decorated)

genvm `v0.2.16` (`387e1a66`), `runners/genlayer-py-std/src/_genlayer_runner.py:88-89`:

> 		if not _get_schema._is_public(meth):
> 			return f'call to private method `{meth}`'
