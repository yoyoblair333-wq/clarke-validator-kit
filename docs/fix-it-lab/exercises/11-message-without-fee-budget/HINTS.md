# Exercise 11: A ping that is cancelled

`contract.py` is correct: `ping()` sends a message to another contract. The transaction comes back `CANCELED`. The mistake is in `send_plan.py`, which decides the fees. Change `send_plan.py` only.

Check your work: `python grade.py 11`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The contract code ran fine; the receipt says how many messages were emitted and how many fee budgets were allocated. Compare the two.

</details>

<details>
<summary>Hint 2</summary>

Each message a transaction emits needs its own fee budget, paid up front. The plain fee estimate does not run your call, so it cannot know that `ping` emits a message.

</details>

<details>
<summary>Hint 3</summary>

Price this exact call from a simulation: return `client.estimate_transaction_fees_for_write(address=address, function_name=function_name, args=args)`.

</details>
