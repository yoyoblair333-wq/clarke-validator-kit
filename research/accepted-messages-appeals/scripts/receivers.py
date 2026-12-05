"""Python mirror of contracts/sink.py's three receivers (naive, keyed first-wins, glonce).

Used by the tests (planted sequences) and by analyze.py, which replays the live Sink log and
checks that the mirror reaches the same counters the contract stored on chain. Stdlib only.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "glonce"))
from glonce import NEW, Glonce  # noqa: E402


def replay(events):
    """events: dicts with kind 'A' (parent, seq, idx, payload) or 'F' (parent, seq, payload=items JSON)."""
    store, keyed, stats = {}, {}, {}
    naive = g_credits = 0
    g_final = {}

    def bump(k, by=1):
        stats[k] = stats.get(k, 0) + by

    for e in events:
        g = Glonce(store)
        parent = e["parent"]
        if e["kind"] == "A":
            if e["payload"] == "approve":
                naive += 1
            kk = parent.lower() + "|" + str(int(e["seq"])) + "|" + str(int(e["idx"]))
            keyed.setdefault(kk, e["payload"])
            v = g.accepted(parent, e["seq"], e["idx"], e["payload"])
            if v == NEW and e["payload"] == "approve":
                g_credits += 1
            bump("acc_" + v)
        else:
            items = json.loads(e["payload"])
            r = g.finalized(parent, e["seq"], items)
            g_credits -= sum(1 for it in r["orphaned"] if it[1] == "approve")
            g_credits += sum(1 for it in r["missing"] if it[1] == "approve")
            bump("fin_" + r["status"])
            bump("fin_confirmed", len(r["confirmed"]))
            bump("fin_orphaned", len(r["orphaned"]))
            bump("fin_missing", len(r["missing"]))
            bump("fin_quarantined", r["quarantined"])
            if r["status"] == "committed":
                g_final[parent.lower() + "|" + str(int(e["seq"]))] = items
    return {"naive_credits": naive, "g_credits": g_credits, "keyed": keyed, "stats": stats, "g_final": g_final}


def parse_log(lines):
    """Sink.dump()['log'] lines -> replay events (in on-chain execution order)."""
    out = []
    for ln in lines:
        kind, parent, seq, rest = ln.split("|", 3)
        if kind == "A":
            idx, rest2 = rest.split("|", 1)
            payload = rest2.rsplit("|keyed=", 1)[0]
            out.append({"kind": "A", "parent": parent, "seq": int(seq), "idx": int(idx), "payload": payload})
        else:
            items = rest[:rest.index("]]") + 2] if "]]" in rest else rest.split("|", 1)[0]
            out.append({"kind": "F", "parent": parent, "seq": int(seq), "idx": None, "payload": items})
    return out
