# Exercise 09: A poll that cannot say who voted (explanation)

Arguments and return values must be types calldata can encode. A `set` is not one, so on GenVM the call fails with only a bare error code. Direct Mode hands the Python object straight back, so a plain Direct Mode test passes. On studionet a returned set failed (kit `research/direct-mode-fidelity`, case RET03, tx `0xc1c0a47e81e4210cca9d7d7e7b10b278ade30ff6e45b4a52a2d6ab59e23e70e9`).

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/examples/snippets.mdx:201`:

> - **Arguments and return values** must be types that can be encoded as calldata, such as `int`, `str`, `bool`, `bytes`, `Address`, lists and dicts.
