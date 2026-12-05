# Amendments to PREREG.md

No rule, threshold, rubric, seed rule or hypothesis was changed. Additions the pre-registration
does not mention (the views `check_structure` and `preview_sample`, the test-document generator,
`verify.py`, `scripts/judge_h2.py`) change none of them. Two notes on the studionet run:

* **N1, client.** The run used genlayer-py 0.19.2, as pinned, from its own virtual environment
  (the Direct Mode environment carries genlayer-py 0.16.3 as a dependency of genlayer-test).
* **N2, optional appeal.** The one optional appeal (of C3's `evaluate`) was attempted after the 28
  planned transactions. genlayer-py refused it while quoting the appeal charge ("Cannot quote an
  active appeal decision"); the session's RPC log shows only the quote call and no send, so no
  transaction reached the network. It is recorded as a failed step and counted against the
  30-transaction cap anyway (29 of 30 counted). It was not retried, and appealability on studionet
  is not claimed as shown.
