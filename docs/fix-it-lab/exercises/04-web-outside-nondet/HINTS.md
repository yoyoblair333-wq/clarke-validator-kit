# Exercise 04: A price feed that calls the web directly

`refresh()` should read a price from a web page and store it. Change `contract.py` only.

Check your work: `python grade.py 04`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The lab refuses the call with rule R5. Which line of `refresh()` touches the outside world?

</details>

<details>
<summary>Hint 2</summary>

On GenLayer each validator fetches the page independently, so a web call must sit inside a non-deterministic block, a function the network runs on every node and then agrees on. Plain contract code cannot call `gl.nondet.web.get`.

</details>

<details>
<summary>Hint 3</summary>

Move the fetch and the parsing into an inner function `fetch()` that returns the price as an `int`, and store `u32(gl.eq_principle.strict_eq(fetch))`. A number from a stable JSON field is safe to compare exactly.

</details>
