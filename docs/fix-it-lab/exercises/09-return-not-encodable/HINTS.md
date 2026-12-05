# Exercise 09: A poll that cannot say who voted

`voters()` should return the names of everyone who voted. Change `contract.py` only.

Check your work: `python grade.py 09`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The lab refuses the return value with rule R4. What type does `voters()` return?

</details>

<details>
<summary>Hint 2</summary>

Return values travel back to the caller as calldata. Calldata has lists, dicts with string keys, strings, numbers, bytes, booleans and addresses. It has no sets (and no floats).

</details>

<details>
<summary>Hint 3</summary>

Return a list instead: `return sorted(self.votes)`, and change the annotation to `list[str]`. Sorting also makes the order the same on every node.

</details>
