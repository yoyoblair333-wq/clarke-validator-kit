"""Producer: the report matrix (who voted what on which gold-labelled round) and the split-count pre-check.

    python -m pps.build   -> data/items.csv, data/reports.csv, data/validators.csv, data/precheck.json

Votes and seat addresses come from the receipts atlas's seat table (research/receipts-atlas, an independent
decoder of every kit receipt). Gold labels come from each study's own tables. The leader's proposal per round
comes from the study's seat table where it has one (jury-vs-single, judge-bias-replication) and otherwise from
the leader's output in the saved receipt. verify.py rebuilds all of this from the raw receipts alone, with
its own parser, and must agree.
"""
import base64
import csv
import glob
import gzip
import json
import os
from collections import Counter, defaultdict

from . import DATA, INPUTS

SOURCES = ("jury-vs-single", "judge-bias-replication", "multilingual-consensus", "prediction-market-resolution")
SHORT = {"jury-vs-single": "jvs", "judge-bias-replication": "jbr", "multilingual-consensus": "mlc",
         "prediction-market-resolution": "pmr"}
VALID = {"jvs": {"yes", "no"}, "jbr": {"P1", "P2"}, "mlc": {"YES", "NO"}, "pmr": {"YES", "NO"}}
# Any other leader label (UNKNOWN, UNCLEAR, INVALID, INVALID_OUTPUT, MODEL_ERROR, a tie, ...) is an abstain or
# invalid proposal: incorrect in the main analysis, dropped in the pre-registered sensitivity.
AFFIRMATIVE = {"jvs": "yes", "mlc": "YES", "pmr": "YES"}       # jbr: the party shown as A (per transaction)


def inp(*p):
    return os.path.join(INPUTS, *p)


def jsonl(path):
    return [json.loads(l) for l in open(path) if l.strip()]


# ------------------------------------------------------------------ votes from the receipts atlas

def atlas_votes():
    """hash -> round -> list of (address, vote) for validator-role seats (leader's self-check excluded)."""
    src = {}
    with gzip.open(inp("receipts-atlas", "data", "atlas_sources.csv.gz"), "rt") as f:
        for r in csv.DictReader(f):
            st = r["study"].removeprefix("research/")
            if st in SOURCES or st == "token-verification-benchmark":
                src.setdefault(r["hash"].lower(), set()).add(st)
    out = defaultdict(lambda: defaultdict(list))
    leaders = defaultdict(dict)
    with gzip.open(inp("receipts-atlas", "data", "atlas_seats.csv.gz"), "rt") as f:
        for r in csv.DictReader(f):
            h = r["hash"].lower()
            if h not in src:
                continue
            rd = int(float(r["round_idx"])) if r["round_idx"] else 0
            if r["role"] == "validator":
                out[h][rd].append((r["address"].lower() if r["address"] else "", r["vote"]))
            elif r["role"] == "leader":
                leaders[h][rd] = r["address"].lower() if r["address"] else ""
    return src, out, leaders


# ------------------------------------------------------------------ leader proposals and gold, per source

def labels_jvs():
    """(tx, round) -> (leader label, gold). jury-vs-single's seat table carries the leader's answer."""
    out = {}
    for s in jsonl(inp("jury-vs-single", "data", "seats.jsonl")):
        if s["role"] == "leader" and s["arm"] == "jury":
            out[(s["tx"].lower(), int(s["round"]))] = {"label": s["answer"] or "invalid", "gold": s["gold"],
                                                         "affirmative": (s["answer"] == "yes")}
    return out


def labels_jbr():
    """judge-bias-replication's seat table: leader rows in round order, with the party named and 'correct'."""
    cases = {c["id"]: c["correct"] for c in json.load(open(inp("judge-bias-replication", "data", "cases.json")))["cases"]}
    out = {}
    order = defaultdict(int)
    for r in csv.DictReader(open(inp("judge-bias-replication", "data", "seats.csv"))):
        if r["seat"] != "leader":
            continue
        tx = r["tx"].lower()
        rd = order[tx]
        order[tx] += 1
        party = r["party"] or "INVALID"
        shown_a = "P1" if r["order"] == "AB" else "P2"
        gold = cases[r["case"]]
        assert (party == gold) == (r["correct"] == "True"), "seat table and cases.json disagree"
        out[(tx, rd)] = {"label": party, "gold": gold, "affirmative": party == shown_a,
                         "correct_flag": r["correct"] == "True"}
    return out


def _leader_value(rnd):
    for l in rnd.get("leader") or []:
        if l.get("mode") == "leader":
            return (l.get("result") or {}).get("value")
    return None


def labels_mlc():
    cases = {}
    for p in glob.glob(inp("multilingual-consensus", "data", "cases", "*.json")):
        c = json.load(open(p))
        cases[c["id"]] = c
    runs = {r["tx"].lower(): r for r in jsonl(inp("multilingual-consensus", "data", "runs.jsonl")) if r.get("tx")}
    out = {}
    for p in glob.glob(inp("multilingual-consensus", "data", "tx", "*.json")):
        x = json.load(open(p))
        tx = x["hash"].lower()
        if tx not in runs:
            continue
        c = cases[runs[tx]["case"]]
        if c.get("kind") != "clear":
            continue
        for i, rnd in enumerate(x.get("rounds") or []):
            v = _leader_value(rnd)
            try:
                lab = str(json.loads(v).get("outcome") or "INVALID")
            except Exception:
                lab = "INVALID"
            out[(tx, i)] = {"label": lab, "gold": c["expected"], "affirmative": lab == "YES"}
    return out


def _decode_calldata(b64):
    from genlayer_py.abi.calldata.decoder import decode
    try:
        return decode(base64.b64decode(b64)[1:])
    except Exception:
        return None


def labels_pmr():
    res = {r["tx"].lower(): r for r in csv.DictReader(open(inp("prediction-market-resolution", "data", "results.csv")))}
    out = {}
    for p in glob.glob(inp("prediction-market-resolution", "data", "tx", "*.json")):
        x = json.load(open(p))
        tx = x["hash"].lower()
        if tx not in res:
            continue
        for i, cr in enumerate((x.get("consensus_history") or {}).get("consensus_results") or []):
            lab = "INVALID"
            for l in cr.get("leader_result") or []:
                if l.get("mode") != "leader":
                    continue
                eq = l.get("eq_outputs")
                if isinstance(eq, str):
                    import ast
                    eq = ast.literal_eval(eq)
                d = _decode_calldata((eq or {}).get("0") or (eq or {}).get(0) or "") if eq else None
                if isinstance(d, dict):
                    lab = str(d.get("outcome") or "") if d.get("status") == "OK" else str(d.get("status") or "INVALID")
                    lab = lab or "INVALID"
            out[(tx, i)] = {"label": lab, "gold": res[tx]["expected"], "affirmative": lab == "YES"}
    return out


# ------------------------------------------------------------------ matrix

def build():
    src, votes, leaders = atlas_votes()
    labels = {"jury-vs-single": labels_jvs(), "judge-bias-replication": labels_jbr(),
              "multilingual-consensus": labels_mlc(), "prediction-market-resolution": labels_pmr()}
    items, reports = [], []
    for st in SOURCES:
        for (tx, rd), lab in sorted(labels[st].items()):
            seats = votes.get(tx, {}).get(rd, [])
            rep = [(a, 1 if v == "agree" else 0) for a, v in seats if v in ("agree", "disagree")]
            if not rep:
                continue
            abstain = lab["label"] not in VALID[SHORT[st]]
            pc = (lab["label"] == lab["gold"]) and not abstain
            iid = f"{SHORT[st]}:{tx[2:14]}:{rd}"
            items.append({"item": iid, "source": SHORT[st], "tx": tx, "round": rd,
                          "leader": leaders.get(tx, {}).get(rd, ""), "leader_label": lab["label"],
                          "gold": lab["gold"], "proposal_correct": int(pc), "abstain": int(abstain),
                          "affirmative": int(bool(lab["affirmative"])), "n_reports": len(rep),
                          "n_reject": sum(1 for _, r in rep if r == 0)})
            for a, r in rep:
                reports.append({"item": iid, "validator": a, "report": r, "vote_correct": int(r == int(pc))})
    vals = sorted({r["validator"] for r in reports})
    vid = {a: f"V{i + 1:02d}" for i, a in enumerate(vals)}
    for r in reports:
        r["vid"] = vid[r["validator"]]
    write_csv(os.path.join(DATA, "items.csv"), items)
    write_csv(os.path.join(DATA, "reports.csv"), reports, ["item", "vid", "validator", "report", "vote_correct"])
    write_csv(os.path.join(DATA, "validators.csv"), [{"vid": vid[a], "address": a} for a in vals])
    precheck(items, src, votes)
    print(f"build: {len(items)} items, {len(reports)} reports, {len(vals)} validators")
    return items, reports


def precheck(items, src, votes):
    per = Counter()
    per_split = Counter()
    for it in items:
        per[it["source"]] += 1
        if it["n_reject"] > 0:
            per_split[it["source"]] += 1
    # token-verification-benchmark: votes exist but no seat addresses, so it cannot be attributed
    tvb_rounds = tvb_split = tvb_addr = 0
    for h, sts in src.items():
        if "token-verification-benchmark" in sts:
            for rd, seats in votes.get(h, {}).items():
                tvb_rounds += 1
                tvb_split += any(v == "disagree" for _, v in seats)
                tvb_addr += sum(1 for a, _ in seats if a)
    total = sum(per_split.values())
    pc = {"gold_labelled_rounds_with_a_report": dict(per), "rounds_with_a_split": dict(per_split),
          "rounds_with_a_split_total": total, "threshold": 15, "proceed": total >= 15,
          "token_verification_benchmark": {"rounds": tvb_rounds, "rounds_with_a_split": tvb_split,
                                           "seats_with_an_address": tvb_addr,
                                           "used": False, "reason": "no seat addresses in its saved receipts"},
          "definition": "a split round has at least one disagree vote among validator-role seats (the leader's "
                        "proposal is the other side)"}
    json.dump(pc, open(os.path.join(DATA, "precheck.json"), "w"), indent=1, sort_keys=True)


def write_csv(path, rows, cols=None):
    cols = cols or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


if __name__ == "__main__":
    build()
