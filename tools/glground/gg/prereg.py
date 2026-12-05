"""Write data/prereg.json once, before any transaction. Refuses to overwrite.

    python -m gg.prereg
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

from . import plan as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prereg.json")
PINNED = ["glground.py", "contracts/ground_probe.py", "src/ground_probe.py", "data/checklists.json",
          "data/checklists.commit.json", "data/blind_questions.json", "data/items_lock.json", "gg/checklists.py",
          "gg/items.py", "gg/plan.py", "gg/live.py"]


def sha_file(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


def main():
    if os.path.exists(OUT):
        print("REFUSING: data/prereg.json exists")
        return 2
    jobs = P.plan()
    d = {
        "schema": "glground.prereg.v1",
        "written_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "network": "studionet (chain 61999), https://studio.genlayer.com/api",
        "item_set": {"file": "research/burden-flip/data/blindspot_v1.json",
                     "sha256": "faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c",
                     "n": 51, "W": 17, "R": 34,
                     "definition": "W = LegalBench items with >= 1 accepted round whose label != gold (jury-vs-single "
                                   "and odsec rounds); R = 2 matched right items per W item. Read-only; never modified."},
        "checklists": {"file": "data/checklists.json", "committed_utc": json.load(open(os.path.join(
            ROOT, "data", "checklists.commit.json")))["committed_utc"],
            "rule": "written from question text only (data/blind_questions.json), before any per-item role, gold "
                    "or source text was read; one checklist per distinct question (28 for 51 items)"},
        "budget": {"max_tx": 70, "planned": len(jobs) + 1, "deploy": 1,
                   "arms": {a: sum(1 for j in jobs if j["arm"] == a) for a in ("main", "shuffled", "repeat")}},
        "plan": jobs,
        "scoring": {
            "answer": "the element-combined yes/no from the transaction's accepted leader output (glground.gg_run); "
                      "if a transaction is not accepted, its last round's leader output, flagged",
            "correct": "answer == gold",
            "reference": "the frozen set's reference_label (W: the most frequent wrong accepted label; R: gold)",
            "whole": "the same leader's whole-question answer (jury-vs-single prompt verbatim), same transaction",
        },
        "claims": {
            "G1": {"what": "element-wise answers correct on W while not breaking R",
                   "pass": "correct on >= 40% of W AND wrong on <= 10% of R AND net gain > 0 with the 95% paired "
                           "bootstrap CI excluding 0",
                   "net_gain": "mean over the 51 items of (element correct - reference correct); 10,000 bootstrap "
                               "resamples stratified by W/R, seed 20261205, percentile interval"},
            "G2": {"what": "quotes behind 'holds'",
                   "pass": ">= 95% of elements the model claimed 'holds' (main arm, scored outputs) carry a quote "
                           "that the code verifies against the pinned text",
                   "report": "fabricated-quote rate = claimed-holds whose quote is not in the source "
                             "(code not_in_source), with Wilson 95% CI; other failure codes separately"},
            "G3": {"what": "whole-vs-element mismatch as a wrongness flag",
                   "pass": "mismatch on >= 50% of W AND on <= 15% of R (main arm)"},
            "G4": {"what": "on-chain = offline",
                   "pass": "for 100% of leader outputs in every round, re-scoring the stored element claims "
                           "offline with glground.py AND with verify.py's independent re-implementation gives "
                           "the on-chain quote checks, combined value and answer"},
        },
        "controls": {
            "shuffled": "18 items (6 W + 12 R) re-run with another question's checklist; PASS if their accuracy "
                        "is >= 15 percentage points below the main arm's accuracy on the same 18 items",
            "noise_floor": "the same 3 items (1 W + 2 R) in 10 repeat transactions; report the share of repeat "
                           "answers that differ from the item's main-arm answer, and per-item agreement",
            "secondary": "element answer vs the same transaction's whole-question answer, on W and on R "
                         "(McNemar exact); this, not the reference label, is the fair same-time comparator",
        },
        "statistics": "Wilson 95% intervals; paired stratified bootstrap (10,000, seed 20261205); McNemar exact",
        "stopping": "no transaction is re-sent once it has a hash; a failed send uses the 2 spare transactions "
                    "at most; no item, checklist or threshold changes after this file",
        "pinned_sha256": {p: sha_file(p) for p in PINNED},
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print("wrote data/prereg.json", d["written_utc"], "planned", d["budget"]["planned"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
