# Amendments to PREREG.md

PREREG.md (sha256 `ea0d07f30dbe3e787235ad43a77b4a4b4a6d99d066ea7155e2de8b4d941ec862`) was committed and pushed in `2c5a8141` before the first transaction. Everything below was decided after transactions had started; none of it changes a rule, a page, a check or the hypothesis.

## A1 (2026-12-05, during the run): resume without re-sending

The run (`scripts/run_studionet.py`) sent the faucet call, the deploy and R01-R07. The R07 transaction (`0xc9b397d1…265d`) was accepted by studionet but stayed `PENDING` at queue position 0 for more than 20 minutes, while R05 and R06 sat in `ACCEPTED` without finalizing. `run_studionet.py` would have recorded a timeout as an error and re-sent R07 on the next start, so I stopped it before the timeout and wrote `scripts/resume_studionet.py`. It adopts R07 by hash (sends nothing for it), sends each remaining probe once, and writes every hash to `run.json` as a pending step before waiting, so nothing can be sent twice. `run_studionet.py` is unchanged (it is a frozen file).

## A2 (2026-12-05): R06 re-sent once

R06's transaction (`0x328baed0…c494`) ended `NO_MAJORITY` with execution `ERROR`. The leader's GenVM result is `INTERNAL_ERROR`, "GenVM crashed 3 times", cause `SENDING_REQUEST`: the host could not reach `http://studio-webdriver:4444/render` for the first spec, the static control page. That is the webdriver service being unreachable, not the rule's outcome, which is the case PREREG.md allows one re-send for. It was re-sent once as `R06_retry` with the same specs. The failed attempt stays in `run.json` and counts against the cap. R06 is scored on the retry; if the retry also fails, R06 has no record and is scored DIFFERS.

The failure came 40 s after R05, whose page holds the renderer's main thread for 38 s on purpose. I cannot see studionet's webdriver logs, so I cannot tell whether R05 caused it or another user's render did; I report the timing as it is.

## A3 (2026-12-05): a second copy of the contract for the remaining probes

While R07 stayed `PENDING`, other senders' transactions created after it were finalizing within seconds, so the queue was blocked for my contract only (R05 and R06 never left `ACCEPTED`). I deployed a second, byte-identical copy of `contracts/render_rules_probe.py` (`deploy2`, same sha256 `097b6568…ccac`) and sent R08-R11 and the R06 retry to it. The probes, specs and checks are unchanged. `runs.json` holds both contracts' records, the first contract's first.

## A4 (2026-12-05): R07 re-sent once to the second contract

The first R07 (`0xc9b397d1…265d`) was still `PENDING` at queue position 0 after 40 minutes, so it had no record. That is not the rule's outcome, so it was re-sent once as `R07_retry` to the second contract. The original stays in `run.json` and counts against the cap. Total: 16 transactions (faucet, 2 deploys, 11 probes, 2 re-sends), exactly the hard cap. `data/studionet/tx_status.json` is a read-only snapshot of every transaction's final status (`scripts/snapshot_status.py`).
