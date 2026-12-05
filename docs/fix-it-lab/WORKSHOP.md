# Running the fix-it lab at a workshop

For a room of 5 to 40 people who have written a little Python and maybe one contract.
One facilitator; a second helper for more than 15 people.

## Before the day

1. On a machine like the attendees' (same OS family), do the README's "Set up" steps and run
   `python grade.py`. Expect `0/12 solved`.
2. Run `python grade.py --solutions`. Expect `12/12 solved`. If not, stop and fix the setup
   before the day.
3. Tell attendees to do the setup at home and bring the `0/12 solved` screenshot. The first run
   downloads the GenVM release from GitHub; a room of 40 doing that on venue Wi-Fi is slow.
4. Have a spare: copy `~/.cache/gltest-direct/` to a USB stick. Copying it into the same place on
   a laptop skips the download.

## The 90-minute plan

| Minutes | What |
|---|---|
| 0-10 | Why this lab: a passing Direct Mode test is not a working contract. Show `python grade.py --rules off` (6/12 "solved" while still broken) next to `python grade.py` (0/12). |
| 10-25 | Together, on the projector: exercise 01. Read the task, run `python grade.py 01`, read the error, fix, run again. Show where the hints and the explanation are. |
| 25-70 | Pairs work through the exercises in their own order. Suggested order for beginners: 01, 02, 08, 10, 07, 09, 03, 12, then 04, 06, 05, 11. |
| 70-85 | Debrief: pick the three most-solved and the least-solved exercise; one pair explains each fix. |
| 85-90 | Everyone runs `python grade.py` and shares their score. |

## Facilitator notes

* **Hints before answers.** Ask "which hint are you on?" before helping. Most pairs need Hint 2,
  few need Hint 3.
* **Don't edit the tests.** Every test is the grader. If a pair's change makes the test pass by
  editing `test_exercise.py`, it does not count.
* **11 and 12 are different.** The contract is correct; the mistake is in `send_plan.py` or
  `clock.py`. Say so if a pair spends ten minutes reading the contract.
* **05 and 06 need a model.** The lab's model is a stand-in that answers in a fixed way; explain
  that real models word things differently each time, which is exactly why 05 fails.
* **The six rules.** If someone asks "but it works in my own Direct Mode test", point them at the
  rules table in the README and at `--rules off`.

## Grading a room

Each attendee can run `python grade.py --json me.json` and send `me.json`. Its `solved` field is
the score; `results` lists each exercise with its last error.
