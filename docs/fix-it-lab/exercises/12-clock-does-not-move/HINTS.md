# Exercise 12: A faucet whose cooldown never ends

`contract.py` is correct: a claim is allowed again once the cooldown has passed. The test waits 3 seconds for a 2-second cooldown and the second claim is still refused. The mistake is in `clock.py`, the helper that lets time pass. Change `clock.py` only.

Check your work: `python grade.py 12`

Open one hint at a time. The reference fix is in `solution/`, with an explanation.

<details>
<summary>Hint 1</summary>

The helper really waits 3 seconds. Does the contract's `datetime.now()` see those seconds?

</details>

<details>
<summary>Hint 2</summary>

In Direct Mode the contract's clock is frozen at the moment the test's VM was created, like a transaction's timestamp. Real time passing does not move it; only the VM's `warp()` does.

</details>

<details>
<summary>Hint 3</summary>

Read the VM's current time, add the seconds, and warp: `now = datetime.fromisoformat(vm._datetime.replace("Z", "+00:00"))`, then `vm.warp((now + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z"))`.

</details>
