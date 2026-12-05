# Exercise 03: Ratings that accept minus three stars (explanation)

Sized integer types are names for `int` (`typing.NewType`), not range-checked classes. `u8(-3)` is `-3`. The only automatic check happens when a value is stored into a sized storage field, and then only against that field's type (here `total: u32`, which can hold 5 - 3 = 2). Any rule your contract needs, such as "1 to 5 stars", must be an explicit check that raises `gl.vm.UserError`.

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/types/primitive.mdx:11`:

> **Important**: Sized integer types (`u8`, `u256`, etc.) are `typing.NewType` aliases that behave like regular Python `int` outside of storage context. Range checking and overflow protection only occur when assigning values to storage fields.
