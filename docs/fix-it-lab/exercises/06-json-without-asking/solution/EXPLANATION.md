# Exercise 06: A moderator that chokes on its own answer (explanation)

Without `response_format="json"`, `exec_prompt` returns the model's text, whatever shape it has. With it, the call returns a parsed dict. Note a trap in Direct Mode: its LLM mock turns any reply that looks like JSON into a dict even without `response_format`, so a plain Direct Mode test can pass while GenVM returns a string (studionet case NDL02 in kit `research/direct-mode-fidelity`, tx `0x2cfc20ea3016c8596f8962c3a839ed214321247a68317f2def78634ba15f87f3`). The lab's rule R6 returns text unless JSON was asked for.

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/crafting-prompts.mdx:36`:

> Without `response_format="json"`, LLMs may wrap output in markdown code fences, add commentary, or return malformed JSON. With it, you get a parsed dict directly.

genvm `v0.2.16` (`387e1a66`), `runners/genlayer-py-std/src/genlayer/gl/nondet/__init__.py:101`:

> 				'response_format': config.get('response_format', 'text'),
