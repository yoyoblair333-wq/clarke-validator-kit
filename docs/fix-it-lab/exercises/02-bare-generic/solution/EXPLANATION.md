# Exercise 02: A scoreboard with a half-written type (explanation)

Storage types are generated from the field annotations, so every generic type must be fully filled in. A bare `TreeMap` leaves its key type `K` and value type `V` open, and the contract fails to load with the bare error `'K'`, which says very little. `TreeMap[str, u32]` gives storage both types.

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/storage.mdx:39`:

>     Only fully instantiated generic types can be used, so `TreeMap` is forbidden, while `TreeMap[str, u256]` is not

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/storage.mdx:51-52`:

>     # b: TreeMap             # ❌ only fully specialized generic types are allowed!
>     b: TreeMap[Address, u256]
