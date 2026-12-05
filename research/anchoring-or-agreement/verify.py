"""Independent verifier. Imports nothing from anchor/. It

  1. re-labels equivalence modes from the study logs, read straight from git at the pinned kit commit;
  2. re-reads the RAW studionet receipts of the two by-design studies (equivalence-benchmark data/tx/*.json and
     greybox-league live/transactions.jsonl.gz) with its own parser, rebuilds every validator seat, and
     recomputes the by-mode odds ratios with statsmodels;
  3. recomputes the full-pool tests (C1, B1, C2, controls) from the atlas seat table with its own join, its own
     mode rules and statsmodels, and re-runs the label-shuffle control with NumPy (different seed);
  4. recomputes the gold-label shares;
  5. checks every number it recomputes against data/results.json.

    python3 verify.py            -> data/verify_report.json (exit 1 if any check fails)
    python3 verify.py --show C2  -> print only the matching checks
"""
import csv
import gzip
import hashlib
import io
import json
import math
import os
import subprocess
import sys
from collections import defaultdict

import numpy as np
from statsmodels.stats.contingency_tables import StratifiedTable
from statsmodels.stats.multitest import multipletests
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
INP = os.path.join(HERE, "data", "inputs")
RES = json.load(open(os.path.join(HERE, "data", "results.json")))
PRE = json.load(open(os.path.join(HERE, "data", "prereg.json")))
COMMIT = json.load(open(os.path.join(INP, "SOURCES.json")))["kit_commit"]
CHECKS = []


def check(name, ours, theirs, tol=1e-4):
    if isinstance(ours, (int, float)) and isinstance(theirs, (int, float)) and not isinstance(ours, bool):
        ok = (math.isnan(ours) and math.isnan(theirs)) or abs(ours - theirs) <= tol * max(1.0, abs(theirs))
    else:
        ok = ours == theirs
    CHECKS.append({"check": name, "verifier": ours, "producer": theirs, "pass": bool(ok)})


def git_bytes(path):
    return subprocess.run(["git", "-C", KIT, "show", f"{COMMIT}:{path}"], capture_output=True, check=True).stdout


def fam(model):
    m = (model or "").strip()
    if not m:
        return ""
    if m.startswith("policy:prd-"):
        m = m[len("policy:prd-"):]
    if "/" in m:
        m = m.split("/", 1)[1]
    if m.endswith("-it"):
        m = m[:-3]
    return m


# ------------------------------------------------------------------ statistics via statsmodels
def st_or(tables):
    """tables: list of [[a, b], [c, d]] -> dict(or, lo, hi, p, se) or None when not estimable."""
    keep = [t for t in tables if (t[0][0] + t[0][1]) > 0 and (t[1][0] + t[1][1]) > 0 and sum(map(sum, t)) >= 2]
    if not keep:
        return None
    arr = np.array(keep, dtype=float).transpose(1, 2, 0)
    stt = StratifiedTable(arr)
    num = sum(t[0][0] * t[1][1] / sum(map(sum, t)) for t in keep)
    den = sum(t[0][1] * t[1][0] / sum(map(sum, t)) for t in keep)
    p = float(stt.test_null_odds(correction=True).pvalue)
    # statsmodels squares (|O - E| - 0.5) even when |O - E| < 0.5; the usual convention (and the producer's)
    # truncates the corrected deviation at 0, i.e. p = 1 there. Apply that convention explicitly.
    o_minus_e = sum(t[0][0] - (t[0][0] + t[0][1]) * (t[0][0] + t[1][0]) / sum(map(sum, t)) for t in keep)
    if abs(o_minus_e) < 0.5:
        p = 1.0
    if num <= 0 or den <= 0:
        return {"or": float("nan"), "lo": float("nan"), "hi": float("nan"), "p": p, "se": float("nan")}
    lo, hi = stt.oddsratio_pooled_confint()
    return {"or": float(stt.oddsratio_pooled), "lo": float(lo), "hi": float(hi), "p": p,
            "se": float(stt.logodds_pooled_se)}


def build_tables(rows, key):
    t = defaultdict(lambda: [[0, 0], [0, 0]])
    for r in rows:
        t[key(r)][0 if r["same"] else 1][0 if r["dis"] else 1] += 1
    return list(t.values())


# ------------------------------------------------------------------ 1. modes from study logs
def logs():
    eqb = {}
    for path in ("research/equivalence-benchmark/data/runs.jsonl", "research/equivalence-benchmark/data/pilot_runs.jsonl"):
        for line in git_bytes(path).decode().splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("tx") and r.get("principle"):
                    eqb[r["tx"].lower()] = r
    lg = json.loads(git_bytes("research/greybox-league/live/season1.json"))
    epmap = {e: c["config"]["ep"] for e, c in lg["contracts"].items()}
    league = {v["tx"].lower(): (v["entry"], epmap[v["entry"]], v["item"]) for v in lg["txs"].values() if v.get("tx")}
    return eqb, league


def mode_of_principle(p):
    return {"comparative": "comparative", "prompt_comparative": "comparative",
            "noncomparative": "noncomparative", "non_comparative": "noncomparative"}.get(p, "blind")


# ------------------------------------------------------------------ 2. raw receipts
def raw_eqbench(eqb):
    rows = []
    for h, r in eqb.items():
        try:
            d = json.loads(git_bytes(f"research/equivalence-benchmark/data/tx/{h}.json"))
        except subprocess.CalledProcessError:
            try:
                d = json.loads(git_bytes(f"research/equivalence-benchmark/data/tx/{h[:2]}{h[2:]}.json"))
            except subprocess.CalledProcessError:
                continue
        for i, rd in enumerate(d.get("rounds") or []):
            leads = [s for s in rd.get("leader") or [] if s.get("mode") == "leader"]
            if not leads:
                continue
            lf = fam(leads[0].get("model"))
            for s in rd.get("validators") or []:
                if s.get("mode") == "validator" and s.get("vote") in ("agree", "disagree") and lf and fam(s.get("model")):
                    rows.append({"hash": h, "round": i, "mode": mode_of_principle(r["principle"]),
                                 "item": r["task"] + "|" + r["item"], "family": fam(s["model"]),
                                 "same": fam(s["model"]) == lf, "dis": s["vote"] == "disagree"})
    return rows


def model_of(nc):
    pm = nc.get("primary_model")
    if isinstance(pm, dict):
        return pm.get("model")
    return nc.get("model")


def raw_league(league):
    rows = []
    raw = gzip.decompress(git_bytes("research/greybox-league/live/transactions.jsonl.gz")).decode()
    for line in raw.splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        h = d["hash"].lower()
        if h not in league:
            continue
        entry, ep, item = league[h]
        for i, rd in enumerate(d["consensus_history"]["consensus_results"]):
            leads = [s for s in rd.get("leader_result") or [] if s.get("mode") == "leader"]
            if not leads:
                continue
            lf = fam(model_of(leads[0]["node_config"]))
            for s in rd.get("validator_results") or []:
                vf = fam(model_of(s["node_config"]))
                if s.get("vote") in ("agree", "disagree") and lf and vf:
                    rows.append({"hash": h, "round": i, "mode": mode_of_principle(ep), "item": item,
                                 "family": vf, "same": vf == lf, "dis": s["vote"] == "disagree"})
    return rows


# ------------------------------------------------------------------ 3. full pool from the atlas table
BLIND_STUDIES = {"research/multilingual-consensus", "research/judge-bias-replication", "research/jury-vs-single",
                 "research/prediction-market-resolution", "integrations/sealedbench", "integrations/x402court",
                 "research/greyboxing-contracts", "tools/glmorph", "research/adversarial", "integrations/gledgar",
                 "integrations/glevm", "integrations/glgit", "integrations/glfx"}
NO_MODEL = {"integrations/gledgar", "integrations/glevm", "integrations/glgit", "integrations/glfx"}


def atlas_pool(eqb, league):
    def rd(n):
        return list(csv.DictReader(io.StringIO(gzip.decompress(open(os.path.join(INP, n), "rb").read()).decode())))
    tx = {t["hash"].lower(): t for t in rd("atlas_tx.csv.gz")}
    seats = rd("atlas_seats.csv.gz")
    cmp_ = json.loads(git_bytes("research/comparator-greyboxing/live/run.json"))
    cmp_tx = {v["tx"].lower() for v in cmp_["txs"].values() if v.get("tx")}
    fee = {}
    for line in git_bytes("research/fee-estimate-accuracy/data/runs.jsonl").decode().splitlines():
        r = json.loads(line)
        if r.get("tx"):
            fee[r["tx"].lower()] = r.get("type")
    lead = {(s["hash"].lower(), s["round_idx"]): s for s in seats if s["role"] == "leader"}
    rows = []
    for s in seats:
        if s["role"] != "validator" or s["vote"] not in ("agree", "disagree") or not s["family"] or not s["address"]:
            continue
        h = s["hash"].lower()
        L = lead.get((h, s["round_idx"]))
        if not L or not L["family"]:
            continue
        t = tx[h]
        study = t["origin_study"]
        contract = (t["contract"] or "").lower()
        llm = True
        if h in eqb:
            mode = mode_of_principle(eqb[h]["principle"])
            contract = (eqb[h].get("contract") or contract).lower()
            llm = not (eqb[h]["task"] == "price" and mode == "blind")
        elif h in league:
            mode = mode_of_principle(league[h][1])
        elif h in cmp_tx:
            mode = "controlled_leader"
        elif study == "research/fee-estimate-accuracy":
            f = fee.get(h)
            mode = "scripted" if f in ("disagree", "appeal_disagree") else ("blind" if f else "unclassified")
            llm = f in ("llm_one", "llm_multi")
        elif study in BLIND_STUDIES:
            mode = "blind"
            llm = study not in NO_MODEL
        else:
            mode = "other"
        if not contract:
            contract = study + ":?"
        rows.append({"hash": h, "mode": mode, "llm": llm, "contract": contract, "family": s["family"],
                     "same": s["family"] == L["family"], "dis": s["vote"] == "disagree", "study": study,
                     "address": s["address"].lower(), "leader_address": (L["address"] or "").lower(),
                     "leader_family": L["family"]})
    return rows


def main():
    show = sys.argv[sys.argv.index("--show") + 1] if "--show" in sys.argv else None
    eqb, league = logs()

    # prereg integrity
    check("prereg: SOURCES.json hash recorded before analysis equals the file now",
          PRE["inputs"]["SOURCES.json_sha256"], hashlib.sha256(open(os.path.join(INP, "SOURCES.json"), "rb").read()).hexdigest())
    check("prereg: modes.csv.gz hash recorded before analysis equals the file now",
          PRE["inputs"]["modes_csv_sha256"], hashlib.sha256(open(os.path.join(HERE, "data", "modes.csv.gz"), "rb").read()).hexdigest())
    check("prereg: power.json hash recorded before analysis equals the file now",
          PRE["inputs"]["power_json_sha256"], hashlib.sha256(open(os.path.join(HERE, "data", "power.json"), "rb").read()).hexdigest())
    check("prereg: written before results (timestamp equals results.json's record)", PRE["written_utc"], RES["prereg_written_utc"])
    for name, info in json.load(open(os.path.join(INP, "SOURCES.json")))["files"].items():
        check(f"input snapshot {name} equals git object at {COMMIT[:7]}", hashlib.sha256(git_bytes(info["from"])).hexdigest(), info["sha256"])

    # 1. mode labels agree with the producer's
    pm = {}
    with gzip.open(os.path.join(HERE, "data", "modes.csv.gz"), "rt") as f:
        for r in csv.DictReader(f):
            pm[r["hash"]] = r["mode"]
    mism = sum(1 for h, r in eqb.items() if h in pm and pm[h] != mode_of_principle(r["principle"]))
    mism += sum(1 for h, v in league.items() if h in pm and pm[h] != mode_of_principle(v[1]))
    check("mode labels: by-design transactions labelled differently from the study logs", mism, 0)

    # 2. raw receipts, by-design studies
    raw = raw_eqbench(eqb) + raw_league(league)
    for m in ("comparative", "noncomparative", "blind"):
        rr = [r for r in raw if r["mode"] == m]
        st = st_or(build_tables(rr, lambda r: r["item"] + "|" + r["family"]))
        P = RES["X1"][m]
        check(f"X1 raw {m}: same-family seats", sum(r["same"] for r in rr), P["same_n"])
        check(f"X1 raw {m}: same-family disagree", sum(r["same"] and r["dis"] for r in rr), P["same_disagree"])
        check(f"X1 raw {m}: other seats", sum(not r["same"] for r in rr), P["other_n"])
        check(f"X1 raw {m}: other disagree", sum((not r["same"]) and r["dis"] for r in rr), P["other_disagree"])
        if st and math.isfinite(st["or"]):
            check(f"X1 raw {m}: MH OR (item strata)", st["or"], P["or_mh"])
            check(f"X1 raw {m}: CI low", st["lo"], P["ci_low"])
            check(f"X1 raw {m}: CI high", st["hi"], P["ci_high"])
            check(f"X1 raw {m}: CMH p", st["p"], P["p"], tol=1e-3)

    # 3. full pool
    pool = atlas_pool(eqb, league)
    check("rows: affinity seats with a classified or unclassified mode", len(pool), RES["rows"])
    atl = st_or(build_tables(pool, lambda r: r["contract"] + "|" + r["family"]))
    check("atlas replication: pooled OR (all modes, contract x family)", atl["or"], RES["atlas_replication"]["or_mh"])
    res = {}
    for m in ("comparative", "noncomparative", "blind", "controlled_leader"):
        rr = [r for r in pool if r["mode"] == m]
        res[m] = st_or(build_tables(rr, lambda r: r["contract"] + "|" + m + "|" + r["family"]))
        P = RES["by_mode"][m]
        check(f"{m}: same-family disagree / seats", [sum(r["same"] and r["dis"] for r in rr), sum(r["same"] for r in rr)],
              [P["same_disagree"], P["same_n"]])
        check(f"{m}: other disagree / seats", [sum((not r["same"]) and r["dis"] for r in rr), sum(not r["same"] for r in rr)],
              [P["other_disagree"], P["other_n"]])
        check(f"{m}: MH OR", res[m]["or"], P["or_mh"])
        check(f"{m}: CI low", res[m]["lo"], P["ci_low"])
        check(f"{m}: CI high", res[m]["hi"], P["ci_high"])
        check(f"{m}: CMH p", res[m]["p"], P["p"], tol=1e-3)
    holm = multipletests([res[m]["p"] for m in ("comparative", "noncomparative", "blind")], method="holm")[1]
    check("C1: Holm p (comparative)", float(holm[0]), RES["C1"]["holm_p"], tol=1e-3)
    check("B1: Holm p (blind)", float(holm[2]), RES["B1"]["holm_p"], tol=1e-3)
    check("C1 verdict", bool(res["comparative"]["or"] < 1 and holm[0] < 0.05), RES["C1"]["pass"])
    check("B1 verdict", bool(res["blind"]["or"] < 1 and holm[2] < 0.05), RES["B1"]["pass"])
    lr = math.log(res["blind"]["or"]) - math.log(res["comparative"]["or"])
    se = math.hypot(res["blind"]["se"], res["comparative"]["se"])
    ratio, p2 = math.exp(lr), 2 * norm.sf(abs(lr / se))
    check("C2: ratio OR_blind / OR_comparative", ratio, RES["C2"]["ratio"])
    check("C2: CI high", math.exp(lr + 1.959963984540054 * se), RES["C2"]["ci_high"])
    check("C2: p", p2, RES["C2"]["p"], tol=1e-3)
    check("C2 verdict", bool(ratio >= 1.5 and p2 < 0.05), RES["C2"]["pass_"])
    check("K2 verdict (placebo CI includes 1)", bool(res["controlled_leader"]["lo"] <= 1 <= res["controlled_leader"]["hi"]), RES["K2"]["pass"])
    det = [r for r in pool if r["mode"] == "blind" and not r["llm"]]
    k3 = st_or(build_tables(det, lambda r: r["contract"] + "|blind|" + r["family"]))
    check("K3: deterministic OR", k3["or"], RES["K3"]["or_mh"])
    check("K3 verdict", bool(k3["lo"] <= 1 <= k3["hi"]), RES["K3"]["pass_"])

    # K1 shuffle, NumPy, different seed
    rng = np.random.default_rng(424242)
    for m in ("blind",):
        rr = [r for r in pool if r["mode"] == m]
        groups = defaultdict(list)
        for r in rr:
            groups[r["contract"] + "|" + r["family"]].append((r["same"], r["dis"]))
        g = [(np.array([a for a, _ in v]), np.array([b for _, b in v])) for v in groups.values()]
        g = [(e, y) for e, y in g if 0 < e.sum() < len(e)]
        null = []
        for _ in range(10000):
            num = den = 0.0
            for e, y in g:
                pe = rng.permutation(e)
                a = np.sum(pe & y)
                b = np.sum(pe & ~y)
                c = np.sum(~pe & y)
                d = np.sum(~pe & ~y)
                n = len(e)
                num += a * d / n
                den += b * c / n
            null.append(num / den if den > 0 else float("inf"))
        null = np.array(null)
        med = float(np.median(null[np.isfinite(null)]))
        check(f"K1 {m}: null median within [0.9, 1.1]", bool(0.9 <= med <= 1.1), RES["K1"][m]["pass"])
        check(f"K1 {m}: no shuffle reached the observed OR (p floor)", int(np.sum(null <= res[m]["or"])), 0)

    # 4. gold shares (blind, decorrelated-consensus seats)
    famof = {}
    for r in pool:
        famof[r["address"]] = r["family"]
        if r["leader_address"]:
            famof[r["leader_address"]] = r["leader_family"]
    gold = list(csv.DictReader(io.StringIO(open(os.path.join(INP, "seats_gold.csv")).read())))
    by = defaultdict(list)
    for s in gold:
        by[s["round_id"]].append(s)
    cnt = defaultdict(lambda: [0, 0])
    for rid, ss in by.items():
        L = [s for s in ss if s["role"] == "leader"]
        if len(L) != 1:
            continue
        lf = famof.get(L[0]["seat"].lower())
        for s in ss:
            vf = famof.get(s["seat"].lower())
            if s["role"] == "validator" and s["vote"] in ("agree", "disagree") and lf and vf:
                k = (L[0]["err"] == "1", lf == vf)
                cnt[k][0] += s["vote"] == "agree"
                cnt[k][1] += 1
    P = RES["X2"]["blind_gold_leader_wrong"]
    check("X2 blind gold, wrong leader: same-family agree / n", cnt[(True, True)], [P["same_agree"], P["same_n"]])
    check("X2 blind gold, wrong leader: other agree / n", cnt[(True, False)], [P["other_agree"], P["other_n"]])
    P = RES["X2"]["blind_gold_leader_right"]
    check("X2 blind gold, right leader: same-family agree / n", cnt[(False, True)], [P["same_agree"], P["same_n"]])
    check("X2 blind gold, right leader: other agree / n", cnt[(False, False)], [P["other_agree"], P["other_n"]])

    passed = sum(c["pass"] for c in CHECKS)
    rep = {"kit_commit": COMMIT, "checks": len(CHECKS), "passed": passed, "results": CHECKS}
    json.dump(rep, open(os.path.join(HERE, "data", "verify_report.json"), "w"), indent=1, default=str)
    for c in CHECKS:
        if show is None or show.lower() in c["check"].lower():
            if show is not None or not c["pass"]:
                print(("PASS " if c["pass"] else "FAIL ") + c["check"], c["verifier"], c["producer"])
    print(f"{passed} of {len(CHECKS)} checks PASS")
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
