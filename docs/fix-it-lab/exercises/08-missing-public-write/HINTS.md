# Exercise 08: A pause button nobody can press

The owner should be able to pause the shop. Change `contract.py` only.

Check your work: `python grade.py 08`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The lab refuses the call with rule R1: `call to private method`. What makes a method public?

</details>

<details>
<summary>Hint 2</summary>

Every method without a `@gl.public...` decorator is internal: other methods of the contract can call it, but no transaction can.

</details>

<details>
<summary>Hint 3</summary>

Put `@gl.public.write` above `def pause(self)`.

</details>
