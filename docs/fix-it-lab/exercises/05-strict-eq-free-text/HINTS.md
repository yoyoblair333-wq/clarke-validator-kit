# Exercise 05: Two nodes that never agree

A leader classifies a review; a validator must reach the same answer. The test plays both nodes, with models that word their answers differently. Change `contract.py` only.

Check your work: `python grade.py 05`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The leader's call works; it is the validator that says no. What exactly does `strict_eq` compare?

</details>

<details>
<summary>Hint 2</summary>

`strict_eq` re-runs your function on each validator and requires the result to be identical, character for character. Two models (or the same model twice) almost never write the same sentence.

</details>

<details>
<summary>Hint 3</summary>

Make the output reproducible: ask for exactly one word (`positive`, `negative` or `neutral`), then normalise it with `.strip().strip(".!").lower()` before returning it to `strict_eq`.

</details>
