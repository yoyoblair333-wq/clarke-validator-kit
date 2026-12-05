"""Raw studionet receipts -> one row per seat of each answer() transaction's deciding round (producer side;
verify.py has its own byte-regex parser)."""
import gzip
import json
import os

from . import DATA

LIVE = os.path.join(DATA, "live")
RAW = os.path.join(LIVE, "transactions.jsonl.gz")
RUN = os.path.join(LIVE, "run.json")
TAG = "SR-OUT v1 "


def parse_line(stdout):
    """-> dict(label, conf, share, role) from the seat's SR-OUT line, or None."""
    for line in (stdout or "").splitlines():
        if not line.startswith(TAG):
            continue
        kv = dict(p.split("=", 1) for p in line[len(TAG):].split() if "=" in p)
        conf = kv.get("conf")
        share = kv.get("share")
        return {"item": kv.get("item"), "role": kv.get("role"), "label": kv.get("label"),
                "conf": int(conf) if conf and conf.isdigit() else None,
                "share": int(share) if share and share.isdigit() else None}
    return None


def records():
    seen = {}
    with gzip.open(RAW, "rt") as f:
        for line in f:
            tx = json.loads(line)
            seen[tx["hash"].lower()] = tx
    return seen


def rounds():
    """item id -> dict(tx, result_name, status, n_rounds, seats=[...]) for the LAST consensus round."""
    run = json.load(open(RUN))
    by_hash = {r["tx"].lower(): k for k, r in run["answers"].items() if r.get("tx")}
    out = {}
    for h, tx in records().items():
        item = by_hash.get(h)
        if item is None:
            continue
        res = (tx.get("consensus_history") or {}).get("consensus_results") or []
        if not res:
            continue
        e = res[-1]
        seats = []
        lead_addr = None
        for r in e.get("leader_result") or []:
            nc = r.get("node_config") or {}
            if r.get("mode") == "leader":
                lead_addr = (nc.get("address") or "").lower()
                kind = "leader"
            else:
                kind = "leader_recheck"
            seats.append((r, kind))
        seats += [(r, "validator") for r in e.get("validator_results") or []]
        rows = []
        for i, (r, kind) in enumerate(seats):
            nc = r.get("node_config") or {}
            rep = parse_line((r.get("genvm_result") or {}).get("stdout"))
            model = nc.get("model") or (nc.get("primary_model") or {}).get("model")
            rows.append({"seat": i, "kind": kind, "address": (nc.get("address") or lead_addr or "").lower(),
                         "model": model, "vote": r.get("vote"), "report": rep})
        out[item] = {"tx": h, "result_name": tx.get("result_name"), "status": tx.get("status"),
                     "n_rounds": len(res), "round_label": e.get("consensus_round"), "seats": rows}
    return out
