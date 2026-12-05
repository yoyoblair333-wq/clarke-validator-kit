# Exercise 02: A scoreboard with a half-written type

The scoreboard adds points per player. Deploying it fails. Change `contract.py` only.

Check your work: `python grade.py 02`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The error is short: `'K'`. Where in the contract could a letter K come from?

</details>

<details>
<summary>Hint 2</summary>

`TreeMap` is generic: it is `TreeMap[K, V]`, a map from a key type K to a value type V. Storage needs to know both to lay the map out.

</details>

<details>
<summary>Hint 3</summary>

Write the full type: `scores: TreeMap[str, u32]` (player name to points).

</details>
