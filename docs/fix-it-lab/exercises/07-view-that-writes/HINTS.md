# Exercise 07: A ticket machine that always prints ticket 1

Each call to `next_ticket()` should hand out the next number. Change `contract.py` only.

Check your work: `python grade.py 07`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The first ticket is right and the second is 1 again. The counter is incremented, but is it saved?

</details>

<details>
<summary>Hint 2</summary>

A `@gl.public.view` method is a read. A read never changes state: whatever it writes is thrown away when it returns.

</details>

<details>
<summary>Hint 3</summary>

Change `@gl.public.view` to `@gl.public.write`. A method that changes storage must be a write (on chain, it is sent as a transaction).

</details>
