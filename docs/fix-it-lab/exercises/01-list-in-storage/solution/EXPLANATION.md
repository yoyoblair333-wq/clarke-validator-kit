# Exercise 01: A guestbook that cannot remember (explanation)

Every field declared in the contract class is persisted, so its type must be one GenLayer knows how to lay out in storage. A Python `list` (and `dict`) is refused when the contract is loaded, with the message `use DynArray`. `DynArray[T]` is the storage version of a list and supports `append`, indexing and `len`.

## Source

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/storage.mdx:34-35`:

> - `list[T]` needs to be replaced with `DynArray[T]`
> - `dict[K, V]` needs to be replaced with `TreeMap[K, V]`

genlayer-docs `a171ba9`, `pages/developers/intelligent-contracts/storage.mdx:48-49`:

>     # c: list[str]           # ❌ `list` is forbidden!
>     c: DynArray[str]
