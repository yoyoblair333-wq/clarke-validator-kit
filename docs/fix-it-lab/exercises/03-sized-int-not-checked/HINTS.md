# Exercise 03: Ratings that accept minus three stars

A rating must be 1 to 5 stars. The test sends `-3` and expects it to be refused, with the total left at 5. Change `contract.py` only.

Check your work: `python grade.py 03`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

Run the test: nothing is raised. So `u8(stars)` did not complain about `-3`. What does `u8(-3)` actually return?

</details>

<details>
<summary>Hint 2</summary>

`u8`, `u32`, `u256` and friends are only checked when a value is written to a storage field. A local variable `s = u8(stars)` is just a Python `int`. Here the running total is still positive after `+ (-3)`, so even the storage check does not fire.

</details>

<details>
<summary>Hint 3</summary>

Check the range yourself before using the value: `if not 1 <= stars <= 5: raise gl.vm.UserError("stars must be between 1 and 5")`.

</details>
