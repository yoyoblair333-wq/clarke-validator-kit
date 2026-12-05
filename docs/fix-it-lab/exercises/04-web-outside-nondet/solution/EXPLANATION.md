# Exercise 04: A price feed that calls the web directly (explanation)

`gl.nondet.*` calls (web requests and LLM prompts) only work inside a non-deterministic block such as a function passed to `gl.eq_principle.strict_eq`. GenVM fails the call otherwise. Direct Mode alone would let it through: run `python grade.py --rules off` and this exercise shows as solved. The lab's rule R5 copies what studionet did with the same mistake (kit `research/direct-mode-fidelity`, case NDW04, tx `0x4b6bc61e069d324cd798ab2c0fb0a3633968b9e55f3c3ad38873a9a7cf6b28c9`, and NDL03 for `exec_prompt`, tx `0xcd187a4aaebc4d410d0a240da79e0cda7ba7e99d0e8a3db993b5a30253e0c3a2`).

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/features/non-determinism.mdx:25`:

> All `gl.nondet.*` calls — web requests, LLM prompts — must be inside a nondet block. They cannot run in regular contract code.

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/features/web-access.mdx:7`:

> Web Access lets Intelligent Contracts fetch external data, send HTTP requests, render web pages, capture screenshots, and handle API errors from non-deterministic blocks. Because leaders and validators make independent web requests, use stable fields or derived summaries when applying the Equivalence Principle to web data.
