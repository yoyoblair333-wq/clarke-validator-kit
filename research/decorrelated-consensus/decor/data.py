"""Build the gold-labelled seat table from data/inputs/ (see data/prereg.json, "data").

Output rows (data/seats_gold.csv): round_id, source, content, tx, round, ts, seat, role, vote, err
  vote: 'lead' for the leader, 'agree'/'disagree' for validators (relative to that round's proposal);
        for odsec seats the seat's own yes/no answer is compared with the round's majority-free reference
        (the leader's answer when the round has a leader, else the first answering seat) so that
        'disagree' means 'answered differently from the reference'. Disagreement between two seats is
        therefore always "their binary answers differ", which is what the gold-free estimator needs.
  err:  1 if the seat's answer is wrong against gold, else 0.
"""
import csv
import glob
import json
import os
from datetime import datetime

from . import DATA

INP = os.path.join(DATA, "inputs")


def _iso_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def content_map():
    m = {}
    for r in csv.DictReader(open(os.path.join(INP, "jvs_items_scored.csv"))):
        m[r["tx"].lower()] = "jvs:" + r["item"]
    for line in open(os.path.join(INP, "jvs_seats.jsonl")):
        r = json.loads(line)
        m.setdefault(r["tx"].lower(), "jvs:" + r["item"])
    for r in csv.DictReader(open(os.path.join(INP, "jbr_txs.csv"))):
        m[r["tx"].lower()] = "jbr:" + "|".join((r["case"], r["manip"], r["order"]))
    for r in csv.DictReader(open(os.path.join(INP, "pmr_results.csv"))):
        m[r["tx"].lower()] = "pmr:" + r["qid"]
    ts = {}
    for line in open(os.path.join(INP, "mlc_runs.jsonl")):
        r = json.loads(line)
        if r.get("tx"):
            m[r["tx"].lower()] = "mlc:" + "|".join((r["case"], r["lang"], r["mode"]))
            if r.get("sent_at"):
                ts[r["tx"].lower()] = _iso_ts(r["sent_at"])
    return m, ts


def pps_rows():
    m, ts_mlc = content_map()
    ts = {r["hash"]: float(r["created_ts"]) for r in csv.DictReader(open(os.path.join(INP, "atlas_created_ts.csv")))
          if r["created_ts"]}
    reports = {}
    for r in csv.DictReader(open(os.path.join(INP, "pps_reports.csv"))):
        reports.setdefault(r["item"], []).append(r)
    out = []
    for it in csv.DictReader(open(os.path.join(INP, "pps_items.csv"))):
        tx = it["tx"].lower()
        rid = it["item"]
        t = ts.get(tx, ts_mlc.get(tx))
        base = {"round_id": rid, "source": it["source"], "content": m.get(tx, it["source"] + ":?" + tx[:12]),
                "tx": tx, "round": int(it["round"]), "ts": t}
        out.append(dict(base, seat=it["leader"].lower(), role="leader", vote="lead",
                        err=1 - int(it["proposal_correct"])))
        for r in reports.get(rid, []):
            out.append(dict(base, seat=r["validator"].lower(), role="validator",
                            vote="agree" if r["report"] == "1" else "disagree", err=1 - int(r["vote_correct"])))
    return out


def odsec_rows():
    runs = [json.loads(x) for x in open(os.path.join(INP, "odsec_runs.jsonl")) if x.strip()]
    job_of = {r["tx"]: r["job"] for r in runs if r.get("event") == "sent"}
    gold = {}
    for line in open(os.path.join(INP, "odsec_items_subset.jsonl")):
        i = json.loads(line)
        gold[i["id"]] = i["gold"]
    out = []
    for f in sorted(glob.glob(os.path.join(INP, "odsec_tx", "*.json"))):
        t = json.load(open(f))
        item = job_of[t["hash"]].split("|")[2]
        g = gold[item]
        ts = _iso_ts(t["created_at"])
        for k, rd in enumerate(t.get("rounds") or []):
            seats = {}
            lead_addr = None
            for s in rd.get("leader") or []:
                v = (s.get("result") or {}).get("value")
                if s.get("mode") == "leader" and v in ("yes", "no"):
                    lead_addr = s["address"].lower()
                    seats[lead_addr] = ("leader", v)
            for s in rd.get("validators") or []:
                v = (s.get("result") or {}).get("value")
                a = s["address"].lower()
                if v in ("yes", "no") and a not in seats:
                    seats[a] = ("validator", v)
            if not seats:
                continue
            ref = seats[lead_addr][1] if lead_addr else next(iter(seats.values()))[1]
            rid = f"odsec:{t['hash'][2:14]}:{k}"
            for a, (role, v) in seats.items():
                out.append({"round_id": rid, "source": "odsec", "content": "jvs:" + item, "tx": t["hash"].lower(),
                            "round": k, "ts": ts, "seat": a, "role": role,
                            "vote": "lead" if role == "leader" else ("agree" if v == ref else "disagree"),
                            "err": int(v != g)})
    return out


FIELDS = ["round_id", "source", "content", "tx", "round", "ts", "seat", "role", "vote", "err"]


def build():
    rows = pps_rows() + odsec_rows()
    rows.sort(key=lambda r: (r["ts"] if r["ts"] is not None else 9e18, r["round_id"], r["role"] != "leader", r["seat"]))
    with open(os.path.join(DATA, "seats_gold.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return rows


def load():
    rows = []
    for r in csv.DictReader(open(os.path.join(DATA, "seats_gold.csv"))):
        r["round"] = int(r["round"])
        r["err"] = int(r["err"])
        r["ts"] = float(r["ts"]) if r["ts"] not in ("", "None") else None
        rows.append(r)
    return rows


def rounds_of(rows):
    """round_id -> list of seat rows (one per distinct seat)."""
    by = {}
    for r in rows:
        by.setdefault(r["round_id"], []).append(r)
    return by


def splits(rows):
    """The two pre-registered splits: {name: (train_round_ids, test_round_ids)}."""
    by = rounds_of(rows)
    meta = sorted(((v[0]["ts"] if v[0]["ts"] is not None else float("inf"), rid, v[0]["source"]) for rid, v in by.items()))
    half = len(meta) // 2
    t_train = {rid for _, rid, _ in meta[:half]}
    t_test = {rid for _, rid, _ in meta[half:]}
    s_train = {rid for _, rid, s in meta if s in ("jbr", "pmr", "mlc")}
    s_test = {rid for _, rid, s in meta if s in ("jvs", "odsec")}
    return {"S_time": (t_train, t_test), "S_study": (s_train, s_test)}
