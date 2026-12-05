# Exercise 10: A tip jar that refuses tips

`tip()` should accept GEN sent with the call. Change `contract.py` only.

Check your work: `python grade.py 10`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The lab refuses the call with rule R2. The method is public, so what else does a method need before it may receive value?

</details>

<details>
<summary>Hint 2</summary>

Sending value to a method is only allowed if the method says it accepts value, as `payable` does in Solidity.

</details>

<details>
<summary>Hint 3</summary>

Change `@gl.public.write` to `@gl.public.write.payable`.

</details>
