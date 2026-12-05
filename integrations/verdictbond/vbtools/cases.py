"""The 12 demo questions, fixed before the live run. All are jury-vs-single items (CC BY 4.0,
LegalBench-derived; text in ../../research/jury-vs-single/data/items.jsonl), chosen by their history in
the calibration corpus so that the demo covers both kinds of verdict:
  HISTORY_UNSTABLE   earlier decisions of the same question disagreed with each other
  HISTORY_OFF_GOLD   earlier decisions agreed with each other but not with the dataset's label
  HISTORY_CALM       earlier decisions agreed with each other and with the label
The bonds are NOT priced from this history: each is priced only from the signals on the receipt
of its own live open_case transaction. The history is used afterwards, to see whether the
live outcome matches it."""
import json
import os

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
ITEMS = os.path.join(KIT, "research", "jury-vs-single", "data", "items.jsonl")

CASES = [
    ("rule-b08be018", "HISTORY_UNSTABLE"),
    ("nli-2d181f48", "HISTORY_UNSTABLE"),
    ("nli-fe22467f", "HISTORY_UNSTABLE"),
    ("rule-e1889fc8", "HISTORY_UNSTABLE"),
    ("merger-0886f6f6", "HISTORY_OFF_GOLD"),
    ("merger-f2c43ecc", "HISTORY_OFF_GOLD"),
    ("nli-475029d7", "HISTORY_OFF_GOLD"),
    ("rule-3626e3fd", "HISTORY_CALM"),
    ("rule-a9070b4e", "HISTORY_CALM"),
    ("clause-344f4e03", "HISTORY_CALM"),
    ("merger-2df4e4d8", "HISTORY_CALM"),
    ("rule-f9d67697", "HISTORY_CALM"),
]
NOT_UNDERWRITTEN = ("merger-2df4e4d8", "rule-f9d67697")   # left on offer: these settle as REFUNDED
LABELS = "YES,NO"


def question(item: dict) -> str:
    return "%s\n\nQuestion: %s" % (item["text"].strip(), item["question"].strip())


def load():
    items = {}
    with open(ITEMS) as f:
        for line in f:
            if line.strip():
                it = json.loads(line)
                items[it["id"]] = it
    return [{"id": cid, "history": h, "question": question(items[cid]), "gold": items[cid]["gold"].upper(),
             "underwrite": cid not in NOT_UNDERWRITTEN} for cid, h in CASES]
