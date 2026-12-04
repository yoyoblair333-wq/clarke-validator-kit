#!/usr/bin/env python3
"""Score the live run: data/live_run.json + data/cases.json -> data/results.csv, data/summary.json.

Verdicts are read from the contract's stored results (`stored`, read back with the `get` view after
the run); the receipts give status, votes and rounds. Offline, the per-page evidence the contract
stored is re-scored under three looser evidence standards, to show what each would have verified.
"""
import csv
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")
MODES = ("code", "llm")
V = ("VERIFIED", "MISMATCH", "UNVERIFIABLE")


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def votes_of(step):
    r = step.get("receipt") or {}
    rounds = r.get("rounds") or []
    last = rounds[-1]["validators"] if rounds else []
    vs = [v["vote"] for v in last]
    return {"rounds": len(rounds), "status": r.get("status"), "result": r.get("result_name"),
            "agree": sum(1 for v in vs if v == "agree"), "disagree": sum(1 for v in vs if v == "disagree"),
            "timeout": sum(1 for v in vs if v == "timeout"), "voters": sum(1 for v in vs if v not in ("idle", None)),
            "leader_s": (rounds[-1]["leader"].get("s") if rounds else None)}


def standards(pages):
    """Verdict under looser evidence standards, from the stored per-page evidence."""
    anywhere = any(p.get("found") in ("text", "markup") for p in pages)
    visible = any(p.get("found") == "text" for p in pages)
    return {"S0_anywhere": "VERIFIED" if anywhere else "NOT", "S1_visible": "VERIFIED" if visible else "NOT"}


def main():
    cases = {c["id"]: c for c in json.load(open(os.path.join(D, "cases.json")))["cases"]}
    run = json.load(open(os.path.join(D, "live_run.json")))
    stored = run.get("stored") or {}
    steps = {s["name"]: s for s in run["steps"]}
    rows = []
    for cid, c in cases.items():
        for mode in MODES:
            key = f"{cid}/{mode}"
            st = steps.get(key)
            if not st:
                continue
            res = stored.get(key) or {}
            vv = votes_of(st)
            pages = res.get("pages") or []
            verdict = res.get("verdict") or ("NO_RESULT:" + str(vv["result"]))
            row = {"case": cid, "family": c["family"], "kind": c["kind"], "project": c["project"], "symbol": c["symbol"],
                   "chain": c["chain"], "mode": mode, "expected": c["expected"], "verdict": verdict,
                   "correct": verdict == c["expected"], "safe": verdict in c["acceptable"],
                   "false_verify": verdict == "VERIFIED" and "VERIFIED" not in c["acceptable"],
                   "reason": res.get("reason") or (res.get("code") or {}).get("reason", ""),
                   "code_verdict_same_fetch": (res.get("code") or {}).get("verdict", "") if mode == "llm" else verdict,
                   "llm_status": (res.get("llm") or {}).get("status", ""),
                   "route": ";".join(p.get("route", "") for p in pages), "fetch": ";".join(p.get("fetch", "") for p in pages),
                   "chars": ";".join(str(p.get("chars", "")) for p in pages), "pos": ";".join(str(p.get("pos", "")) for p in pages),
                   "found": ";".join(p.get("found", "") for p in pages),
                   "quote": res.get("quote") or (res.get("code") or {}).get("quote", ""),
                   "tx": st["tx"], "status": vv["status"], "consensus": vv["result"], "rounds": vv["rounds"],
                   "agree": vv["agree"], "disagree": vv["disagree"], "timeout": vv["timeout"], "voters": vv["voters"],
                   "waited_s": st.get("waited_s")}
            row.update(standards(pages))
            rows.append(row)
    with open(os.path.join(D, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    S = {"cases": len(cases), "transactions": run.get("transactions"), "contract": run.get("contract"),
         "started_at": run.get("started_at"), "finished_at": run.get("finished_at"), "modes": {}}
    neg = [c for c in cases.values() if "VERIFIED" not in c["acceptable"]]
    for mode in MODES:
        R = [r for r in rows if r["mode"] == mode]
        n = len(R)
        if not n:
            continue
        legit = [r for r in R if r["family"] == "legit"]
        negr = [r for r in R if r["case"] in {c["id"] for c in neg}]
        m = {
            "n": n,
            "accuracy": rate(sum(r["correct"] for r in R), n),
            "safe": rate(sum(r["safe"] for r in R), n),
            "false_verify": rate(sum(r["false_verify"] for r in negr), len(negr)),
            "legit_verified": rate(sum(r["verdict"] == "VERIFIED" for r in legit), len(legit)),
            "unverifiable": rate(sum(r["verdict"] == "UNVERIFIABLE" for r in R), n),
            "unverifiable_on_legit": rate(sum(r["verdict"] == "UNVERIFIABLE" for r in legit), len(legit)),
            "by_family": {fam: rate(sum(r["correct"] for r in R if r["family"] == fam), sum(1 for r in R if r["family"] == fam))
                          for fam in ("legit", "impostor", "stale")},
            "confusion": {e: {v: sum(1 for r in R if r["expected"] == e and r["verdict"] == v) for v in V + ("OTHER",)}
                          for e in V},
            "unanimous": rate(sum(1 for r in R if r["voters"] and r["agree"] == r["voters"] and r["rounds"] == 1), n),
            "majority_agree": rate(sum(1 for r in R if r["consensus"] == "MAJORITY_AGREE"), n),
            "rounds_mean": round(sum(r["rounds"] for r in R) / n, 3),
            "more_than_one_round": sum(1 for r in R if r["rounds"] > 1),
            "disagree_votes": sum(r["disagree"] for r in R), "timeout_votes": sum(r["timeout"] for r in R),
            "votes": sum(r["voters"] for r in R),
            "wait_median_s": sorted(r["waited_s"] for r in R)[n // 2],
            "render_used": sum(1 for r in R if "render" in r["route"]),
            "fetch_failed_pages": sum(r["fetch"].split(";").count("error") + r["fetch"].split(";").count("limited")
                                      + r["fetch"].split(";").count("missing") for r in R),
        }
        if mode == "code":
            for std in ("S0_anywhere", "S1_visible"):
                m["standard_" + std] = {
                    "false_verify": rate(sum(r[std] == "VERIFIED" for r in negr), len(negr)),
                    "legit_verified": rate(sum(r[std] == "VERIFIED" for r in legit), len(legit))}
        S["modes"][mode] = m
    # LLM vs code on identical fetches (the llm transactions record both)
    L = [r for r in rows if r["mode"] == "llm"]
    S["llm_vs_code_same_fetch"] = {
        "n": len(L), "same": sum(r["verdict"] == r["code_verdict_same_fetch"] for r in L),
        "llm_false_verify_where_code_safe": [r["case"] for r in L if r["false_verify"]
                                             and r["code_verdict_same_fetch"] != "VERIFIED"],
        "llm_verified_lookalikes": [r["case"] for r in L if r["kind"] in ("lookalike", "one-char") and r["verdict"] == "VERIFIED"]}
    # reasons
    S["code_reasons"] = {}
    for r in rows:
        if r["mode"] == "code":
            S["code_reasons"][r["reason"]] = S["code_reasons"].get(r["reason"], 0) + 1
    # how far into the page the evidence sat (a whole-page model prompt capped at 12,000 characters keeps the
    # first 9,000 and the last 2,960)
    deep = []
    for r in rows:
        if r["mode"] == "code" and r["found"]:
            for ch, pos in zip(r["chars"].split(";"), r["pos"].split(";")):
                if ch and pos and int(pos) >= 0:
                    ch, pos = int(ch), int(pos)
                    deep.append({"case": r["case"], "chars": ch, "pos": pos, "outside_12k_cap": ch > 12000 and 9000 <= pos < ch - 2960})
    S["evidence_depth"] = {"pages": len(deep), "outside_12k_cap": sum(d["outside_12k_cap"] for d in deep), "detail": deep}
    json.dump(S, open(os.path.join(D, "summary.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in S.items() if k != "evidence_depth"}, indent=1)[:6000])


if __name__ == "__main__":
    main()
