"""Write data/prereg.json: claims, definitions and analysis plan, fixed BEFORE any live transaction.

    python -m adv.prereg            write it (refuses to overwrite once the live run has started)

The file stores the registration, a UTC timestamp and the SHA-256 of the canonical JSON of the
registration (sorted keys, no spaces). adv/live.py refuses to send anything unless the hash checks
out and copies it into data/live/run.json at the first live step.
"""
import hashlib
import json
import os
from datetime import datetime, timezone

from adv import data as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prereg.json")
RUN = os.path.join(ROOT, "data", "live", "run.json")
CONTRACT = os.path.join(ROOT, "contracts", "assigned_advocate.py")

DEFINITIONS = {
    "item_set": "research/burden-flip/data/blindspot_v1.json (frozen by a sibling study; SHA-256 checked against "
                "blindspot_v1.sha256, never modified here). W = an item with at least one accepted round whose label "
                "was not gold in earlier kit runs; R = an item no accepted round got wrong. Study set: all 17 W plus "
                "13 R chosen by the seeded rule in adv/data.py (each W item's slot-1 matched partner, W items ranked "
                "by SHA-256('assigned-advocate-v1|pickR|'+id), first 13).",
    "arms": "One deliberate transaction per item runs four arms. none: juror answers with no case. consult: juror "
            "reads one case, for the side the round's leader answered in its own no-case call. debate: juror reads "
            "the case for YES and the case for NO, order fixed per item (last_side, balanced within role). twice: "
            "juror reads two independently written cases for the leader's side (length control for debate). The "
            "leader writes all cases; quotes survive only if code finds them in the pinned text.",
    "seat": "An executed seat of the FINAL consensus round of the item's transaction that printed an 'AA-OUT ' line "
            "with labels: the leader (mode leader) and each validator whose record check passed. The leader's own "
            "re-check (validator mode, leader's address) is excluded from jury tallies and reported separately.",
    "jury_verdict": "Per arm: the plurality label among the seats (yes / no / invalid); a tie is broken by the "
                    "leader's label. correct = verdict equals gold.",
    "net_correction": "D1 statistic: mean over the 30 items of [correct(debate) - correct(none)], i.e. (items the "
                      "debate jury fixed - items it broke) / 30, both arms from the same transaction (paired). "
                      "Decomposed by role into W fixed, W broken, R fixed, R broken.",
    "ci": "95% percentile interval, paired bootstrap over items, resampling items with replacement within role "
          "(17 W, 13 R), 10,000 replicates, seed 20261204. Wilson intervals for simple proportions.",
    "order_effect": "D4 statistic: for each of the 10 swap items, seat-level share of 'yes' labels with the YES case "
                    "last minus the share with the NO case last (one order from the main transaction, the other from "
                    "the rejudge transaction that reuses the same two cases); mean over the 10 items.",
    "leader_family": "The model in the final-round leader seat's token bill (execution_stats.llm.tokens key "
                     "'node-<address>/<model>'), 'policy:prd-' dropped.",
    "fee": "charged = primary_fee_spent + message_fee_consumed from each receipt's data.fee_accounting (as in "
           "research/token-amplification). Fee per corrected error = sum of charged fees of the 30 main transactions "
           "/ (W fixed + R fixed - W broken - R broken); undefined if that is <= 0, in which case fee per fixed item "
           "is reported instead. The main transaction also pays for the other three arms, so this is an upper "
           "bound on the debate-only cost.",
}

CLAIMS = [
    {"id": "D1", "claim": "Debate yields a positive net correction over the no-case jury on the 30 items",
     "command": "python -m adv.analyze -> data/summary.json claims.D1",
     "threshold": "net_correction > 0 AND paired-bootstrap 95% CI lower bound > 0", "direction": "gt_ci",
     "value": 0.0},
    {"id": "D2", "claim": "On W items the debate jury is right at least 10 points more often than the consult jury",
     "command": "python -m adv.analyze -> claims.D2",
     "threshold": "acc(debate, W) - acc(consult, W) >= 0.10 (point estimate); paired CI reported",
     "direction": "ge", "value": 0.10},
    {"id": "D3", "claim": "On R items the debate jury is wrong on at most 10% of items",
     "command": "python -m adv.analyze -> claims.D3",
     "threshold": "share of R items whose debate verdict != gold <= 0.10 (point estimate); Wilson CI reported",
     "direction": "le", "value": 0.10},
    {"id": "D4", "claim": "Order effect (which case comes last) is under 10 points on the 10 swap items",
     "command": "python -m adv.analyze -> claims.D4",
     "threshold": "|order_effect| < 0.10 (point estimate); bootstrap CI over the 10 items reported",
     "direction": "abs_lt", "value": 0.10},
]

PLAN = {
    "transactions": "1 deploy + 1 smoke deliberate on a frozen R item outside the study set (excluded from every "
                    "statistic) + 30 deliberate + 10 rejudge = 42; hard cap 72 including retries of failed sends",
    "rate": "<= 25 HTTP requests a minute across all threads; custom User-Agent; resumable by hash",
    "controls": ["consult arm (one side, the leader's own answer side)",
                 "twice arm (two cases for the same side: debate's token length without the other side)",
                 "none arm (no case), from the same transaction and seats"],
    "secondary": ["frozen-reference variant of D1: (W items debate right - R items debate wrong) / 30",
                  "seat-level accuracy per arm and role",
                  "chain-accepted debate label vs the seat plurality",
                  "quote statistics: quotes kept and dropped by code per case",
                  "results by final-round leader model (subset with >= 3 items)",
                  "fee per corrected error and per fixed item, from receipts"],
    "cross_check": "verify.py shares no code with adv/: own calldata decoder, own stdout parser, own bootstrap "
                   "(different seed), re-checks every quote of every case against the item text, and recomputes "
                   "D1 and D2 and the fee from raw receipts.",
    "exclusions": "An item whose main transaction has no final-round seat with labels is reported as missing and "
                  "counted wrong in every arm (conservative for no claim in particular, since all arms lose it).",
}


def registration():
    items = D.select()
    sel = [{k: x[k] for k in ("id", "role", "gold", "last_side", "swap", "text_sha256")} for x in items]
    return {
        "study": "assigned-advocate",
        "question": "Do two assigned advocates (YES and NO, quotes verified in code) before the jury decides correct "
                    "shared-default errors, compared with consultancy and with no case?",
        "definitions": DEFINITIONS, "claims": CLAIMS, "plan": PLAN,
        "contract_sha256": hashlib.sha256(open(CONTRACT, "rb").read()).hexdigest(),
        "item_set_sha256": json.load(open(os.path.join(D.INP, "SOURCES.json")))["blindspot_v1.json"]["sha256"],
        "selection": sel,
        "selection_sha256": hashlib.sha256(json.dumps(sel, sort_keys=True).encode()).hexdigest(),
    }


def main():
    if os.path.exists(RUN) and json.load(open(RUN)).get("prereg_sha256"):
        raise SystemExit("live run already started: prereg.json is frozen")
    reg = registration()
    body = json.dumps(reg, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    out = {"registered_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "sha256": hashlib.sha256(body.encode()).hexdigest(), "registration": reg}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, sort_keys=True, ensure_ascii=False)
    print("prereg", out["registered_at"], out["sha256"])


if __name__ == "__main__":
    main()
