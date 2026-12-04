"""Build the observed status sequences that the model is checked against.

Inputs
  --studionet DIR [DIR ...]  folders of studionet transaction JSON (eth_getTransactionByHash
                             results, either bare or wrapped in {"result": ...})
  data/conformance/chain_classes.json  path classes reconstructed from published Bradbury and
                             retired-deployment ("d3") event counts in this repository

Outputs (in data/conformance/)
  studionet_transactions.jsonl  one compact line per studionet transaction
  traces.json                   distinct sequences with counts, ready for check_traces.py
"""
import argparse
import collections
import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data", "conformance")


def collapse(labels):
    """Drop consecutive duplicates (a status log can repeat a status, e.g. PENDING>PENDING)."""
    out = []
    for x in labels:
        if not out or out[-1] != x:
            out.append(x)
    return out


def studionet_record(r):
    ch = r.get("consensus_history") or {}
    rounds = []
    raw = []
    for cr in ch.get("consensus_results", []):
        sc = list(cr.get("status_changes", []))
        rounds.append({"round": cr.get("consensus_round"), "statuses": sc})
        raw += sc
    cur = list(ch.get("current_status_changes", []))
    raw += cur
    return {
        "hash": r.get("hash"),
        "created_at": r.get("created_at"),
        "status": r.get("status"),
        "rotations": r.get("config_rotation_rounds"),
        "initial_validators": r.get("num_of_initial_validators"),
        "rounds": rounds,
        "current": cur,
        "raw_sequence": raw,
        "sequence": collapse(raw),
        "duplicate_dropped": len(raw) != len(collapse(raw)),
    }


def load_studionet(dirs):
    recs = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, "*.json"))):
            try:
                j = json.load(open(f))
            except (ValueError, OSError):
                continue
            if not isinstance(j, dict):
                continue
            # a JSON-RPC response wraps the record in "result"; a bare record has its own
            # integer "result" field, so unwrap only when the history is not at the top
            r = j if "consensus_history" in j else j.get("result")
            if not isinstance(r, dict) or "consensus_history" not in r or not r.get("hash"):
                continue
            recs.setdefault(r["hash"], studionet_record(r))
    return [recs[h] for h in sorted(recs)]


def build(studionet_dirs):
    txs = load_studionet(studionet_dirs)
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "studionet_transactions.jsonl"), "w") as f:
        for t in txs:
            f.write(json.dumps(t, sort_keys=True) + "\n")
    groups = collections.OrderedDict()
    for t in txs:
        if t["status"] not in ("FINALIZED", "CANCELED"):
            continue  # still in flight: not a complete sequence
        key = (tuple(t["sequence"]), t["rotations"])
        g = groups.setdefault(key, {"source": "studionet", "sequence": list(key[0]),
                                    "rotations": key[1], "appeal_labels": False,
                                    "timed": False, "count": 0, "examples": []})
        g["count"] += 1
        if len(g["examples"]) < 3:
            g["examples"].append(t["hash"])
    traces = list(groups.values())
    chain = json.load(open(os.path.join(DATA, "chain_classes.json")))
    for c in chain["classes"]:
        traces.append({"source": c["source"], "id": c["id"], "sequence": c["sequence"],
                       "rotations": c.get("rotations", 3), "appeal_labels": True,
                       "timed": c.get("timed", False), "window_ticks": c.get("window_ticks"),
                       "count": c["count"], "evidence": c["evidence"], "group": c["group"],
                       "note": c.get("note", "")})
    for k, t in enumerate(traces):
        t.setdefault("id", "S%02d" % k)
        t.setdefault("group", t["id"])
    json.dump({"traces": traces}, open(os.path.join(DATA, "traces.json"), "w"), indent=1)
    return txs, traces


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--studionet", nargs="+", required=True)
    a = ap.parse_args()
    txs, traces = build(a.studionet)
    print("studionet transactions:", len(txs), " distinct traces:", len(traces))
