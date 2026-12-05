# Exercise 06: A moderator that chokes on its own answer

The moderator asks the model for a JSON verdict and stores it. Change `contract.py` only.

Check your work: `python grade.py 06`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The error is a `JSONDecodeError` at the very first character. Print what the model actually returned.

</details>

<details>
<summary>Hint 2</summary>

The prompt *says* "reply as JSON", but `exec_prompt` was not *asked* for JSON. Models then like to wrap JSON in a markdown fence with a friendly sentence in front.

</details>

<details>
<summary>Hint 3</summary>

Pass `response_format="json"` to `gl.nondet.exec_prompt`. It then returns a parsed `dict`, so drop the `json.loads` and read `reply["allowed"]` directly.

</details>
