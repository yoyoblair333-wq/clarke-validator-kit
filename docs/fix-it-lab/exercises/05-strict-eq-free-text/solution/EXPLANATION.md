# Exercise 05: Two nodes that never agree (explanation)

`strict_eq` is for results that every node can reproduce exactly: its validator runs the same function and compares with `==`. Free text from a language model fails that comparison even when the meaning agrees, so the transaction never reaches agreement. Either reduce the answer to a small fixed set of values (as here) or use a comparative or non-comparative validator that judges meaning.

On studionet: the docs' own `strict_eq` over page text did not reach consensus (kit `docs/docs-contracts-deployed`, snippets B02, tx `0x9c3938747fab3df8e287b775347ccdc8a8ce37d6d9626477c54fab2205b3fec1`, and B06, tx `0x0fbbf06b9395b4cd1b615c3ea82be9b2894566703908c69076fbcf2e73130736`). The lab runs the validator on your machine by re-running the function, as the strict_eq validator does (see `PREREG_AMENDMENTS.md`, A1).

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/equivalence-principle.mdx:16-19`:

> Can validators reproduce the exact same normalized output?
> ├── YES → strict_eq
> │         Exact match. Use when outputs are deterministic or can be
> │         canonicalized (e.g., JSON with sort_keys=True).

genvm `v0.2.16` (`387e1a66`), `runners/genlayer-py-std/src/genlayer/gl/eq_principle.py:33-37`:

> 	def validator_fn(
> 		leaders_res: vm.Result,
> 	) -> bool:
> 		my_res = vm.spawn_sandbox(fn)
> 		return my_res == leaders_res
