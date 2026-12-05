# Exercise 01: A guestbook that cannot remember

The guestbook should keep every message. Deploying it fails before any message is signed. Make `test_exercise.py` pass by changing `contract.py` only.

Check your work: `python grade.py 01`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The failure happens while the contract is loaded, before `sign` ever runs. Look at the error text and at the type of the one stored field.

</details>

<details>
<summary>Hint 2</summary>

Contract fields are stored on chain, and a plain Python `list` has no on-chain layout. GenLayer has its own list type for storage.

</details>

<details>
<summary>Hint 3</summary>

Change `entries: list[str]` to `entries: DynArray[str]`. Nothing else needs to change: `append` and `len` work the same.

</details>
