"""Build data/rounds.csv: one row per gold-labelled consensus round with a leader proposal (see data/prereg.json).

Columns: round_id, source, family, task, tx, round, ts, leader, label, a, d, abstain, err
  a = 1 (leader) + validators voting agree; d = validators voting disagree; err = 1 if the proposal is wrong.
"""
import csv
import glob
import json
import os
from datetime import datetime

from . import DATA

INP = os.path.join(DATA, "inputs")
FIELDS = ["round_id", "source", "family", "task", "tx", "round", "ts", "leader", "label", "a", "d", "abstain", "err"]


def _iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def _maps():
    fam, task, ts = {}, {}, {}
    for r in csv.DictReader(open(os.path.join(INP, "jvs_items_scored.csv"))):
        fam[r["tx"].lower()] = r["item"]
        task[r["tx"].lower()] = "jvs:" + r["type"]
    for line in open(os.path.join(INP, "jvs_seats.jsonl")):
        r = json.loads(line)
        fam.setdefault(r["tx"].lower(), r["item"])
        task.setdefault(r["tx"].lower(), "jvs:" + r["type"])
    for r in csv.DictReader(open(os.path.join(INP, "jbr_txs.csv"))):
        fam[r["tx"].lower()] = "jbr:" + r["case"]
        task[r["tx"].lower()] = "jbr:" + r["manip"]
    for r in csv.DictReader(open(os.path.join(INP, "pmr_results.csv"))):
        fam[r["tx"].lower()] = "pmr:" + r["qid"]
        task[r["tx"].lower()] = "pmr:" + r["cls"]
    for line in open(os.path.join(INP, "mlc_runs.jsonl")):
        r = json.loads(line)
        if r.get("tx"):
            fam[r["tx"].lower()] = "mlc:" + r["case"]
            task[r["tx"].lower()] = "mlc:" + r["mode"]
            if r.get("sent_at"):
                ts[r["tx"].lower()] = _iso(r["sent_at"])
    for r in csv.DictReader(open(os.path.join(INP, "atlas_created_ts.csv"))):
        if r["created_ts"]:
            ts[r["hash"].lower()] = float(r["created_ts"])
    return fam, task, ts


def pps_rounds():
    fam, task, ts = _maps()
    rep = {}
    for r in csv.DictReader(open(os.path.join(INP, "pps_reports.csv"))):
        rep.setdefault(r["item"], []).append(int(r["report"]))
    out = []
    for it in csv.DictReader(open(os.path.join(INP, "pps_items.csv"))):
        tx = it["tx"].lower()
        votes = rep.get(it["item"], [])
        out.append({"round_id": it["item"], "source": it["source"], "family": fam[tx], "task": task[tx], "tx": tx,
                    "round": int(it["round"]), "ts": ts[tx], "leader": it["leader"].lower(),
                    "label": it["leader_label"].strip().lower(), "a": 1 + sum(1 for v in votes if v == 1),
                    "d": sum(1 for v in votes if v == 0), "abstain": int(it["abstain"]),
                    "err": 1 - int(it["proposal_correct"])})
    return out


def odsec_rounds():
    runs = [json.loads(x) for x in open(os.path.join(INP, "odsec_runs.jsonl")) if x.strip()]
    job = {r["tx"]: r["job"] for r in runs if r.get("event") == "sent"}
    items = {}
    for line in open(os.path.join(INP, "odsec_items_subset.jsonl")):
        i = json.loads(line)
        items[i["id"]] = i
    out = []
    for f in sorted(glob.glob(os.path.join(INP, "odsec_tx", "*.json"))):
        t = json.load(open(f))
        item = job[t["hash"]].split("|")[2]
        gold = items[item]["gold"]
        for k, rd in enumerate(t.get("rounds") or []):
            lead, lv = None, None
            for s in rd.get("leader") or []:
                v = (s.get("result") or {}).get("value")
                if s.get("mode") == "leader" and v in ("yes", "no"):
                    lead, lv = s["address"].lower(), v
            if lead is None:
                continue
            a, d = 1, 0
            seen = {lead}
            for s in rd.get("validators") or []:
                v = (s.get("result") or {}).get("value")
                addr = s["address"].lower()
                if v in ("yes", "no") and addr not in seen:
                    seen.add(addr)
                    if v == lv:
                        a += 1
                    else:
                        d += 1
            out.append({"round_id": "odsec:%s:%d" % (t["hash"][2:14], k), "source": "odsec", "family": item,
                        "task": "jvs:" + items[item]["type"], "tx": t["hash"].lower(), "round": k,
                        "ts": _iso(t["created_at"]), "leader": lead, "label": lv, "a": a, "d": d, "abstain": 0,
                        "err": int(lv != gold)})
    return out


def build():
    rows = pps_rounds() + odsec_rounds()
    rows.sort(key=lambda r: (r["ts"], r["round_id"]))
    with open(os.path.join(DATA, "rounds.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return rows


INT = ("round", "a", "d", "abstain", "err")


def load():
    rows = []
    for r in csv.DictReader(open(os.path.join(DATA, "rounds.csv"))):
        for c in INT:
            r[c] = int(r[c])
        r["ts"] = float(r["ts"])
        rows.append(r)
    return rows
