"""Independent verifier. Imports nothing from pps/ or contracts/.

It rebuilds the report matrix from the RAW receipts only (each study's data/tx/*.json, copied into
data/inputs/), with its own parser: seat addresses and votes from the receipts' own round records (not from the
receipts atlas), leader labels from the leader's output (prediction-market leader outputs are read with a byte
regex, not the GenLayer calldata decoder), and gold labels from the studies' item/case files (judge-bias via
cases.json and each run's party_at, not via its seat table). It then recomputes every headline number with its
own numpy code and compares with data/summary.json, data/scores.csv and data/reports.csv, and checks the
on-chain result straight from the raw studionet receipts in data/live/.

    python verify.py            -> data/verify_report.json; exit 1 if any check fails
"""
import base64
import csv
import glob
import hashlib
import json
import os
import re
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
IN = os.path.join(DATA, "inputs")
ADDR = re.compile(r"0x[0-9a-fA-F]{40}")
checks = []


def check(name, got, want, tol=None):
    if tol is not None:
        ok = got is not None and want is not None and abs(float(got) - float(want)) <= tol
    else:
        ok = got == want
    checks.append({"check": name, "recomputed": got, "reported": want, "result": "PASS" if ok else "FAIL"})


def jl(p):
    return [json.loads(x) for x in open(p) if x.strip()]


# ------------------------------------------------------------------ raw receipts -> rounds

def compact_rounds(x):
    """Studies that saved compact receipts: rounds[i].leader / .validators."""
    out = []
    for rnd in x.get("rounds") or []:
        lead_addr, lead_val = None, None
        for l in rnd.get("leader") or []:
            if l.get("mode") == "leader":
                lead_addr = (l.get("address") or "").lower()
                lead_val = (l.get("result") or {}).get("value")
        votes = [((v.get("address") or "").lower(), v.get("vote")) for v in rnd.get("validators") or []
                 if v.get("mode") == "validator"]
        out.append((lead_addr, lead_val, votes))
    return out


def raw_rounds(x):
    """Full gen_getTransaction dumps: consensus_history.consensus_results[i]."""
    out = []
    for cr in (x.get("consensus_history") or {}).get("consensus_results") or []:
        lead_addr, label = None, "INVALID"
        for l in cr.get("leader_result") or []:
            if l.get("mode") != "leader":
                continue
            m = ADDR.search(str(l.get("node_config")))
            lead_addr = m.group(0).lower() if m else None
            eq = str(l.get("eq_outputs"))
            b = re.search(r"['\"]0['\"]\s*:\s*['\"]([A-Za-z0-9+/=]+)['\"]", eq)
            if b:
                raw = base64.b64decode(b.group(1))
                st = re.search(rb"status.(OK|MODEL_ERROR|[A-Z_]+)", raw)
                oc = re.search(rb"outcome.([A-Z_]+)", raw)
                if st and st.group(1) == b"OK" and oc:
                    label = oc.group(1).decode()
                elif st:
                    label = st.group(1).decode()
        votes = []
        for v in cr.get("validator_results") or []:
            m = ADDR.search(str(v.get("node_config")))
            votes.append((m.group(0).lower() if m else "", v.get("vote")))
        out.append((lead_addr, label, votes))
    return out


def load_txs(study):
    return {json.load(open(p))["hash"].lower(): json.load(open(p)) for p in glob.glob(os.path.join(IN, study, "data", "tx", "*.json"))}


def rebuild():
    rows = []      # (source, tx, round, leader_label, gold, valid_labels, affirmative_label, votes)
    # jury-vs-single
    items = {i["id"]: i for i in jl(os.path.join(IN, "jury-vs-single", "data", "items.jsonl"))}
    runs = {}
    for r in jl(os.path.join(IN, "jury-vs-single", "data", "runs.jsonl")):
        if r.get("tx"):
            runs[r["tx"].lower()] = r
    for tx, x in load_txs("jury-vs-single").items():
        r = runs.get(tx)
        if not r:
            continue
        item = r.get("item") or r["job"].split("|")[-1]
        if item not in items:
            continue
        for i, (la, lv, votes) in enumerate(compact_rounds(x)):
            lab = str(lv).strip().lower() if lv is not None else "invalid"
            rows.append(("jvs", tx, i, lab, items[item]["gold"], {"yes", "no"}, lab == "yes", votes))
    # judge-bias-replication
    cases = {c["id"]: c["correct"] for c in json.load(open(os.path.join(IN, "judge-bias-replication", "data", "cases.json")))["cases"]}
    runs = {}
    for r in jl(os.path.join(IN, "judge-bias-replication", "data", "runs.jsonl")):
        if r.get("tx"):
            runs[r["tx"].lower()] = r
    for tx, x in load_txs("judge-bias-replication").items():
        r = runs.get(tx)
        if not r:
            continue
        for i, (la, lv, votes) in enumerate(compact_rounds(x)):
            try:
                w = json.loads(lv)["winner"]
            except Exception:
                w = None
            lab = r["party_at"].get(w, "INVALID") if w in ("A", "B") else "INVALID"
            rows.append(("jbr", tx, i, lab, cases[r["case"]], {"P1", "P2"}, w == "A", votes))
    # multilingual-consensus (clear cases only)
    mcases = {}
    for p in glob.glob(os.path.join(IN, "multilingual-consensus", "data", "cases", "*.json")):
        c = json.load(open(p))
        mcases[c["id"]] = c
    runs = {r["tx"].lower(): r for r in jl(os.path.join(IN, "multilingual-consensus", "data", "runs.jsonl")) if r.get("tx")}
    for tx, x in load_txs("multilingual-consensus").items():
        r = runs.get(tx)
        if not r or mcases[r["case"]]["kind"] != "clear":
            continue
        for i, (la, lv, votes) in enumerate(compact_rounds(x)):
            m = re.search(r'"outcome"\s*:\s*"([A-Z_]+)"', str(lv))
            lab = m.group(1) if m else "INVALID"
            rows.append(("mlc", tx, i, lab, mcases[r["case"]]["expected"], {"YES", "NO"}, lab == "YES", votes))
    # prediction-market-resolution
    res = {r["tx"].lower(): r for r in csv.DictReader(open(os.path.join(IN, "prediction-market-resolution", "data", "results.csv")))}
    for tx, x in load_txs("prediction-market-resolution").items():
        if tx not in res:
            continue
        for i, (la, lab, votes) in enumerate(raw_rounds(x)):
            rows.append(("pmr", tx, i, lab, res[tx]["expected"], {"YES", "NO"}, lab == "YES", votes))
    return rows


# ------------------------------------------------------------------ own scoring code (numpy, floats)

def ca_np(item_of, agent_of, rep, is_real):
    """Correlated Agreement, deterministic expected-penalty form, vectorised per agent."""
    item_of, agent_of, rep, is_real = map(np.asarray, (item_of, agent_of, rep, is_real))
    agents = np.unique(agent_of)
    # Delta from ordered pairs of real reports on one item
    real_idx = np.where(is_real)[0]
    joint = np.zeros((2, 2))
    groups = defaultdict(list)
    for k in range(len(item_of)):
        groups[item_of[k]].append(k)
    for t, ks in groups.items():
        rr = [rep[k] for k in ks if is_real[k]]
        c1 = sum(rr)
        c0 = len(rr) - c1
        joint[1, 1] += c1 * (c1 - 1)
        joint[0, 0] += c0 * (c0 - 1)
        joint[0, 1] += c0 * c1
        joint[1, 0] += c0 * c1
    p = joint / joint.sum()
    marg = p.sum(axis=1)
    S = (p - np.outer(marg, marg) > 0).astype(float)
    cnt = {a: np.bincount(rep[agent_of == a], minlength=2).astype(float) for a in agents}
    tot = {a: cnt[a].sum() for a in agents}
    out = {}
    for a in agents:
        vals = []
        for k in np.where(agent_of == a)[0]:
            if tot[a] < 2:
                continue
            fa = cnt[a].copy()
            fa[rep[k]] -= 1
            fa /= tot[a] - 1
            for j in groups[item_of[k]]:
                b = agent_of[j]
                if b == a or not is_real[j] or tot[b] < 2:
                    continue
                fb = cnt[b].copy()
                fb[rep[j]] -= 1
                fb /= tot[b] - 1
                vals.append(S[rep[k], rep[j]] - fa @ S @ fb)
        if vals:
            out[a] = (float(np.mean(vals)), len(vals))
    return out


def spearman_np(x, y):
    def rank(v):
        v = np.asarray(v, float)
        order = v.argsort(kind="mergesort")
        r = np.empty(len(v))
        r[order] = np.arange(1, len(v) + 1)
        for u in np.unique(v):                      # average ranks for ties
            m = v == u
            r[m] = r[m].mean()
        return r
    rx, ry = rank(x), rank(y)
    return float(np.corrcoef(rx, ry)[0, 1])


# ------------------------------------------------------------------ main

def main():
    S = json.load(open(os.path.join(DATA, "summary.json")))
    rows = rebuild()
    items = []
    reports = []
    for src, tx, rd, lab, gold, valid, aff, votes in rows:
        rep = [(a, 1 if v == "agree" else 0) for a, v in votes if v in ("agree", "disagree")]
        if not rep:
            continue
        pc = int(lab in valid and lab == gold)
        iid = f"{src}:{tx[2:14]}:{rd}"
        items.append({"item": iid, "source": src, "pc": pc, "abstain": int(lab not in valid), "aff": int(aff),
                      "round": rd, "n_reject": sum(1 - r for _, r in rep)})
        for a, r in rep:
            reports.append((iid, a, r, int(r == pc)))
    check("items", len(items), S["data"]["items"])
    check("reports", len(reports), S["data"]["reports"])
    check("validators", len({a for _, a, _, _ in reports}), S["data"]["validators"])
    check("split items", sum(1 for i in items if i["n_reject"] > 0), S["data"]["split_items"])
    check("reject votes", sum(1 - r for _, _, r, _ in reports), S["data"]["reject_votes"])
    check("proposals correct", sum(i["pc"] for i in items), S["data"]["proposals_correct"])
    check("abstain or invalid proposals", sum(i["abstain"] for i in items), S["data"]["abstain_or_invalid_proposals"])
    vc = sum(c for *_, c in reports)
    check("vote accuracy, all reports", [vc, len(reports)], S["data"]["vote_accuracy_all"][:2])
    by_src = defaultdict(int)
    for i in items:
        by_src[i["source"]] += 1
    check("items by source", dict(by_src), S["data"]["items_by_source"])

    # the producer's matrix, cell by cell (it was built from the receipts atlas, this from raw receipts)
    vid = {r["address"]: r["vid"] for r in csv.DictReader(open(os.path.join(DATA, "validators.csv")))}
    prod = {(r["item"], r["validator"]): (int(r["report"]), int(r["vote_correct"]))
            for r in csv.DictReader(open(os.path.join(DATA, "reports.csv")))}
    mine = {(t, a): (r, c) for t, a, r, c in reports}
    check("report matrix identical, cell by cell", mine == prod, True)

    # scores, own code
    ids = sorted(i["item"] for i in items)
    aff = {i["item"]: i["aff"] for i in items}
    T, A, R, K = [], [], [], []
    for t, a, r, _ in reports:
        T.append(t); A.append(vid[a]); R.append(r); K.append(True)
    for t in ids:
        for name, r in (("S_always_agree", 1), ("S_constant_yes", aff[t])):
            T.append(t); A.append(name); R.append(r); K.append(False)
    sc_rows = {r["agent"]: r for r in csv.DictReader(open(os.path.join(DATA, "scores.csv")))}
    # the random probe uses the producer's seeded draw: read its reports from the published matrix
    idx = json.load(open(os.path.join(DATA, "matrix_index.json")))
    seat_name = idx["seats"]
    item_name = idx["items"]
    for line in open(os.path.join(DATA, "matrix.csv")).read().splitlines()[1:]:
        it, seat, r, k = line.split(",")
        if seat_name[seat] == "S_random":
            T.append(item_name[it]); A.append("S_random"); R.append(int(r)); K.append(False)
    ca = ca_np(T, A, R, K)
    worst = max(abs(ca[a][0] - int(sc_rows[a]["ca_ppm"]) / 1e6) for a in ca)
    check("CA score of every seat (numpy floats vs exact ppm), max abs difference < 1.5e-6", worst < 1.5e-6, True)
    check("CA pairs per seat", {a: ca[a][1] for a in ca}, {a: int(r["ca_pairs"]) for a, r in sc_rows.items() if r["ca_pairs"] not in ("", "0")})

    # gold accuracy and eligibility
    acc = defaultdict(list)
    for t, a, r, c in reports:
        acc[vid[a]].append(c)
    elig = [a for a, r in sc_rows.items() if r["eligible"] == "1"]
    for a in elig:
        check(f"gold accuracy {a}", round(float(np.mean(acc[a])), 6), float(sc_rows[a]["gold_accuracy"]), tol=1e-6)
    items_scored = defaultdict(set)
    for t, a, r, _ in reports:
        items_scored[vid[a]].add(t)
    check("eligible validators (>= 30 scored items)", sorted(elig),
          sorted(a for a in items_scored if len(items_scored[a]) >= 30 and ca.get(a, (0, 0))[1] > 0))
    rho = spearman_np([ca[a][0] for a in elig], [np.mean(acc[a]) for a in elig])
    check("C1 Spearman(CA, gold accuracy)", round(rho, 4), S["C1"]["spearman_ca_vs_gold"], tol=1e-4)

    # C2 on the full data, and the majority-agreement contrast
    check("always-agree CA is exactly 0", int(sc_rows["S_always_agree"]["ca_ppm"]), 0)
    probe_max = max(ca[p][0] for p in ("S_always_agree", "S_constant_yes", "S_random"))
    check("full data: all three probes below every eligible validator",
          all(ca[a][0] > probe_max for a in elig), S["C2"]["full_data_all_three_bottom3"])
    maj = defaultdict(list)
    grp = defaultdict(list)
    for t, a, r, k in zip(T, A, R, K):
        grp[t].append((a, r, k))
    for t, reps in grp.items():
        ones = 1 + sum(r for _, r, k in reps if k)
        zeros = sum(1 - r for _, r, k in reps if k)
        m = 1 if ones >= zeros else 0
        for a, r, _ in reps:
            maj[a].append(int(r == m))
    check("always-agree majority agreement", round(float(np.mean(maj["S_always_agree"])), 4),
          S["C2"]["contrast_majority"]["always_agree_majority_agreement"], tol=1e-4)
    pool = elig + ["S_always_agree", "S_constant_yes", "S_random"]
    mv = np.array([np.mean(maj[a]) for a in pool])
    aa = float(np.mean(maj["S_always_agree"]))
    rank_from_bottom = float((mv < aa).sum() + ((mv == aa).sum() + 1) / 2)
    check("always-agree majority rank from bottom", rank_from_bottom,
          S["C2"]["contrast_majority"]["always_agree_rank_from_bottom"], tol=1e-9)

    # C3 from the raw studionet receipts
    live = json.load(open(os.path.join(DATA, "live_run.json")))
    mat = open(os.path.join(DATA, "matrix.csv")).read()
    msha = hashlib.sha256(mat.encode()).hexdigest()
    check("matrix SHA-256", msha, S["matrix_sha256"])
    offline = sorted(((int(r["seat"]), int(r["ca_ppm"]), int(r["ca_pairs"]), int(r["scored_items"])) for r in sc_rows.values()))
    offline = ["%d:%d:%d:%d" % x for x in offline]
    n_tx = 0
    for s in live["steps"]:
        raw = json.load(open(os.path.join(DATA, "live", s["tx"] + ".json")))
        n_tx += 1
        check(f"{s['name']}: receipt hash", raw["hash"].lower(), s["tx"].lower())
        check(f"{s['name']}: accepted by majority", raw.get("result_name"), "MAJORITY_AGREE")
        if s["name"].startswith("compute"):
            txt = None
            for l in raw["consensus_data"]["leader_receipt"]:
                txt = l["result"]["payload"]["readable"]
            ret = json.loads(txt)
            check(f"{s['name']}: on-chain matrix hash", ret["matrix_sha256"], msha)
            check(f"{s['name']}: on-chain scores byte-identical to offline", json.dumps(ret["scores"]), json.dumps(offline))
    check("studionet transactions sent (budget 10)", n_tx <= 10 and n_tx == S["C3"]["transactions_sent"], True)

    fails = [c for c in checks if c["result"] != "PASS"]
    rep = {"checks": checks, "total": len(checks), "passed": len(checks) - len(fails)}
    json.dump(rep, open(os.path.join(DATA, "verify_report.json"), "w"), indent=1, default=str)
    print(f"verify: {rep['passed']} of {rep['total']} checks PASS")
    for c in fails:
        print("FAIL", c["check"], "recomputed", str(c["recomputed"])[:200], "reported", str(c["reported"])[:200])
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
