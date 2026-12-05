"""Load validator seats: from the receipts atlas (pinned, read-only) and from studionet receipts fetched by
`glweather refresh`. Both end up in one row shape:

    rid, hash, round_idx, t (unix seconds or None), address, family, gateway, vote, source
"""
import csv
import gzip
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
ATLAS = os.path.join(KIT, "research", "receipts-atlas", "data")
DATA = os.path.join(HERE, "data")
LIVE = os.path.join(DATA, "studionet", "receipts.jsonl")

VOTES = {"agree", "disagree", "timeout", "idle"}


def _num(x):
    try:
        return float(x) if x not in (None, "") else None
    except ValueError:
        return None


def read_csv_gz(path):
    with gzip.open(path, "rt", newline="") as f:
        return list(csv.DictReader(f))


def family_of(model):
    """'policy:prd-gemma-4-31b-it' -> 'gemma-4-31b'; 'anthropic/claude-sonnet-5.5' -> 'claude-sonnet-5.5'."""
    if not model:
        return ""
    m = str(model).strip()
    m = re.sub(r"^policy:prd-", "", m)
    m = m.split("/")[-1]
    m = re.sub(r"-it$", "", m)
    return m


def atlas_seats(atlas_dir=ATLAS):
    """Validator seats with an address and a vote, exactly the atlas's analysis set, plus a time per seat."""
    tx = {t["hash"]: t for t in read_csv_gz(os.path.join(atlas_dir, "atlas_tx.csv.gz"))}
    rounds = {}
    for r in read_csv_gz(os.path.join(atlas_dir, "atlas_rounds.csv.gz")):
        rounds[(r["hash"], r["round_idx"])] = r
    out = []
    for s in read_csv_gz(os.path.join(atlas_dir, "atlas_seats.csv.gz")):
        if s["role"] != "validator" or not s["vote"] or not s["address"]:
            continue
        r = rounds.get((s["hash"], s["round_idx"]))
        t = _num(r["pending_ts"]) if r else None
        if t is None:
            t = _num(tx[s["hash"]]["created_ts"]) if s["hash"] in tx else None
        rid = s["hash"] + ":" + (s["round_idx"] if s["round_idx"] != "" else "-1")
        out.append({"rid": rid, "hash": s["hash"], "round_idx": s["round_idx"], "t": t, "address": s["address"].lower(),
                    "family": s["family"], "gateway": s["provider"], "vote": s["vote"], "source": "atlas"})
    return out


# ------------------------------------------------------------------ studionet receipts (eth_getTransactionByHash)

def _vote(v):
    v = (v or "").lower()
    return {"nottimeout": "timeout", "not_vote": "idle"}.get(v, v)


def decode_tx(tx, registry=None):
    """A Studio GenLayer transaction (eth_getTransactionByHash result) -> list of seat rows (validators only).
    Every consensus round in consensus_history.consensus_results is one round; the seat's model and gateway come
    from its own node_config.primary_model (idle seats often carry an empty node_config: then from `registry`,
    {address_lower: {"family": ..., "gateway": ...}} built from sim_getAllValidators), its time from the round's
    PENDING timestamp."""
    registry = registry or {}
    rows = []
    h = tx.get("hash")
    ch = tx.get("consensus_history") or {}
    results = ch.get("consensus_results") or []
    created = tx.get("created_timestamp") or tx.get("created_at")
    for i, rnd in enumerate(results):
        mon = rnd.get("monitoring") or {}
        t = mon.get("PENDING") or mon.get("PROPOSING")
        if t is None and isinstance(created, (int, float)):
            t = created
        for seat in rnd.get("validator_results") or []:
            nc = seat.get("node_config") or {}
            pm = nc.get("primary_model") or {}
            v = _vote(seat.get("vote"))
            if not nc.get("address") or v not in VOTES:
                continue
            addr = nc["address"].lower()
            reg = registry.get(addr, {})
            rows.append({"rid": f"{h}:{i}", "hash": h, "round_idx": str(i), "t": float(t) if t is not None else None,
                         "address": addr, "family": family_of(pm.get("model")) or reg.get("family", ""),
                         "gateway": pm.get("provider") or reg.get("gateway", ""), "vote": v, "source": "studionet"})
    return rows


def live_seats(path=LIVE):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                out.extend(json.loads(ln)["seats"])
    return out


def all_seats(atlas_dir=ATLAS, live=LIVE):
    """Atlas seats plus refreshed studionet seats whose round is not already in the atlas."""
    a = atlas_seats(atlas_dir)
    seen = {s["rid"] for s in a}
    hashes = {s["hash"] for s in a}
    b = [s for s in live_seats(live) if s["hash"] not in hashes and s["rid"] not in seen]
    return a + b


def impute_labels(seats):
    """family_i / gateway_i: the validator's own configured family and gateway, filled in for seats whose receipt
    copy did not carry them. Each address has exactly one non-empty (family, gateway) over the day (checked here;
    the atlas reports 20 of 20 validators on one configured model). Raises if an address has two."""
    from collections import Counter, defaultdict
    lab = defaultdict(Counter)
    for s in seats:
        if s["family"] or s["gateway"]:
            lab[s["address"]][(s["family"], s["gateway"])] += 1
    best = {}
    for a, c in lab.items():
        full = {k for k in c if k[0] and k[1]}
        if len(full) > 1:
            raise ValueError("address %s has more than one configured family/gateway: %s" % (a, sorted(full)))
        best[a] = next(iter(full)) if full else c.most_common(1)[0][0]
    for s in seats:
        f, g = best.get(s["address"], ("", ""))
        s["family_i"] = s["family"] or f
        s["gateway_i"] = s["gateway"] or g
    return seats
