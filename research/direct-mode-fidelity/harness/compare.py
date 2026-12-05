#!/usr/bin/env python3
"""Apply the frozen comparison rules (PREREG.md) to the logs and write the matrix.

    python3 harness/compare.py      # writes results/matrix.json and results/MATRIX.md

Inputs: prereg.json, data/direct_{A,B,C}.jsonl, data/studionet.jsonl,
        and (if present) data/repro_*.jsonl for the reproduction runs.
Stdlib only (plus harness/normlib.py, also stdlib only).
"""
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import normlib  # noqa: E402
from classify import CLASS, DOC_LINES  # noqa: E402


def load_jsonl(p):
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def studionet_jobs(path):
    jobs = defaultdict(dict)
    for e in load_jsonl(path):
        jobs[e["job"]].setdefault(e["event"], e)   # first record of each event wins
    return jobs


def no_consensus(rc):
    st = (rc.get("status_name") or "").upper()
    rn = (rc.get("result_name") or "").upper()
    return "UNDETERMINED" in st or "DISAGREE" in rn or "NO_MAJORITY" in rn


def studionet_side(case, job):
    """Return dict(outcome, value, message, dump, txs) or None if the job is incomplete."""
    if "dump" not in job:
        return None
    dep = job["deployed"]["receipt"]
    txs = {"deploy": job["deploy_sent"]["tx"]}
    dl = dep.get("leader_result") or {}
    if not isinstance(dl, dict):
        dl = {"status": normlib.leader_result(dl)[0]}
    dump_rec = job["dump"].get("dump") or {}
    dump = dump_rec.get("value") if dump_rec.get("ok") else None
    if dl.get("status") != "return":
        return dict(outcome="deploy_error", value=None, message=str(dl.get("payload")), dump=None, txs=txs)
    if case["call"] is None:
        return dict(outcome="deploy_ok", value=None, message=None, dump=dump, txs=txs)
    cl = job.get("called")
    if cl is None:
        return None
    if cl["mode"] == "read":
        if cl["ok"]:
            return dict(outcome="ok", value=normlib.from_python(cl["value_py"]), message=None, dump=dump, txs=txs)
        return dict(outcome="vm_error", value=None, message=cl["error"], dump=dump, txs=txs)
    txs["call"] = cl["tx"]
    rc = cl["receipt"]
    st, val, msg = normlib.leader_result(rc.get("leader_result") or {})
    if no_consensus(rc):
        out = dict(outcome="no_consensus", value=None, message=None)
    elif st == "return":
        out = dict(outcome="ok", value=val, message=None)
    elif st == "rollback":
        out = dict(outcome="user_error", value=None, message=msg)
    else:
        out = dict(outcome="vm_error", value=None, message=msg)
    out.update(dump=dump, txs=txs, gl_status=st, result_name=rc.get("result_name"),
               status_name=rc.get("status_name"))
    return out


def direct_side(r):
    return dict(outcome=r["outcome"], value=r.get("value"), message=r.get("message"),
                dump=r.get("dump"), exc_type=r.get("exc_type"))


def key(side):
    return (side["outcome"], normlib.canon(side["value"]) if side.get("value") is not None else None,
            side.get("message") if side["outcome"] == "user_error" else None, side.get("dump"))


def diff(d, s):
    f = []
    dep_ok = {"deploy_ok", "ok", "user_error", "vm_error", "no_consensus"}
    if d["outcome"] != s["outcome"]:
        f.append("outcome")
    elif d["outcome"] == "ok" and normlib.canon(d["value"]) != normlib.canon(s["value"]):
        f.append("value")
    elif d["outcome"] == "user_error" and d.get("message") != s.get("message"):
        f.append("message")
    if d["outcome"] in dep_ok and s["outcome"] in dep_ok and d.get("dump") != s.get("dump"):
        f.append("storage")
    return f


def build(direct_files, studio_file, prereg, job_tag="main"):
    jobs = studionet_jobs(studio_file)
    direct = defaultdict(dict)
    for arm, p in direct_files.items():
        for r in load_jsonl(p):
            direct[(arm, r["case"])][r["run"]] = r
    rows = []
    for case in prereg["cases"]:
        cid = case["id"]
        reps = [j for j in sorted(jobs) if j.startswith(cid + "#" + job_tag)]
        sides = [studionet_side(case, jobs[j]) for j in reps]
        s = sides[0] if sides and sides[0] else None
        row = {"id": cid, "cat": case["cat"], "title": case["title"], "predict": case["predict"],
               "expect": case["expect"], "studionet": s, "studionet_jobs": reps, "arms": {}}
        if len(sides) > 1 and all(sides):
            row["studionet_repeat_identical"] = len({json.dumps(key(x), sort_keys=True) for x in sides}) == 1
            row["studionet_repeat_txs"] = [x["txs"] for x in sides]
        for arm in direct_files:
            runs = direct.get((arm, cid), {})
            if not runs:
                continue
            r1 = runs.get(1)
            if r1["outcome"] == "not_applicable":
                row["arms"][arm] = {"verdict": "not_applicable"}
                continue
            d1 = direct_side(r1)
            unstable = 2 in runs and key(direct_side(runs[2])) != key(d1)
            if s is None:
                verdict, fields = "pending", []
            elif s["outcome"] == "deploy_error" and case["call"] is not None and d1["outcome"] != "deploy_error":
                verdict, fields = "invalid", ["studionet deployment failed"]
            else:
                fields = diff(d1, s)
                verdict = "diverge" if fields else "match"
            msg_kept = None
            if s and d1["outcome"] == "vm_error" and s["outcome"] == "vm_error":
                msg_kept = bool(d1.get("message")) and d1["message"] in (s.get("message") or "")
            row["arms"][arm] = {"verdict": verdict, "fields": fields, "direct": d1, "direct_unstable": unstable,
                                "vm_error_message_retained": msg_kept}
        a = row["arms"].get("A", {})
        if a.get("verdict") == "diverge":
            cl = CLASS.get(cid, ("undocumented", "not yet classified"))
            row["doc_class"], row["doc_note"] = cl
        rows.append(row)
    return rows


def summarize(rows):
    S = {}
    for arm in ("A", "B", "C"):
        v = Counter(r["arms"].get(arm, {}).get("verdict") for r in rows if arm in r["arms"])
        S[arm] = dict(v)
    ctl = [r for r in rows if r["cat"] == "control"]
    S["controls_match_A"] = sum(1 for r in ctl if r["arms"]["A"]["verdict"] == "match")
    S["controls_total"] = len(ctl)
    rep = [r for r in rows if "studionet_repeat_identical" in r]
    S["repeat_identical"] = sum(1 for r in rep if r["studionet_repeat_identical"])
    S["repeat_total"] = len(rep)
    tests = [r for r in rows if r["cat"] != "control" and r["arms"]["A"]["verdict"] in ("match", "diverge")]
    S["tests_decided_A"] = len(tests)
    S["divergent_A"] = sum(1 for r in tests if r["arms"]["A"]["verdict"] == "diverge")
    S["prediction_correct_A"] = sum(1 for r in tests if r["arms"]["A"]["verdict"] == r["predict"])
    S["by_class_A"] = dict(Counter(r["cat"] for r in tests if r["arms"]["A"]["verdict"] == "diverge"))
    S["doc_classes_A"] = dict(Counter(r.get("doc_class") for r in tests if r["arms"]["A"]["verdict"] == "diverge"))
    S["direct_unstable_A"] = sorted(r["id"] for r in rows if r["arms"]["A"].get("direct_unstable"))
    S["A_vs_B_same_verdict"] = sum(1 for r in tests if r["arms"].get("B", {}).get("verdict") == r["arms"]["A"]["verdict"])
    S["A_vs_C_same_verdict"] = sum(1 for r in tests if r["arms"].get("C", {}).get("verdict") == r["arms"]["A"]["verdict"])
    S["B_not_applicable"] = sorted(r["id"] for r in rows if r["arms"].get("B", {}).get("verdict") == "not_applicable")
    S["comparison_valid"] = (S["controls_match_A"] == S["controls_total"] and S["repeat_identical"] == S["repeat_total"])
    return S


def short(side):
    if side is None:
        return "-"
    o = side["outcome"]
    if o == "ok" and side.get("value") is not None:
        v = side["value"]
        t = v.get("t")
        if t == "other":
            return f"ok {v['type']}"
        if "v" in v and t in ("str", "int", "bool", "addr", "bytes"):
            vs = str(v["v"])
            return f"ok {t} {vs[:18]}{'…' if len(vs) > 18 else ''}"
        return f"ok {t}"
    if o == "user_error":
        return "rollback"
    if o == "vm_error":
        return f"error {side.get('exc_type') or ''}".strip()
    return o


def markdown(rows, S):
    L = ["# Results matrix", "",
         f"Arm A = genlayer-test 0.29.2 (runner `1jb45aa8…`, same as studionet). "
         f"B = genlayer-test `aa8f27f`, C = genlayer-test 0.30.2 (both runner `1zr6nqk5…`).", "",
         f"* Controls matching in A: **{S['controls_match_A']}/{S['controls_total']}**; studionet repeat identical: "
         f"**{S['repeat_identical']}/{S['repeat_total']}**; comparison valid: **{S['comparison_valid']}**",
         f"* Test cases decided in A: **{S['tests_decided_A']}**, divergent: **{S['divergent_A']}**, "
         f"predictions correct: **{S['prediction_correct_A']}/{S['tests_decided_A']}**",
         f"* Divergences by documentation class (A): {json.dumps(S['doc_classes_A'], sort_keys=True)}",
         f"* Same verdict as A: B {S['A_vs_B_same_verdict']}/{S['tests_decided_A']}, C {S['A_vs_C_same_verdict']}/{S['tests_decided_A']} "
         f"(B/C not applicable: {', '.join(S['B_not_applicable']) or 'none'})",
         f"* Direct result differs between its two runs (A): {', '.join(S['direct_unstable_A']) or 'none'}", "",
         "| Case | Class | What | Studionet (GenVM) | Direct A | A | Fields | B | C | Predicted | Docs | Studionet txs |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        a = r["arms"].get("A", {})
        s = r["studionet"]
        tx = ""
        if s:
            tx = " ".join(f"`{v[:10]}…`" for v in s["txs"].values())
        L.append("| {id} | {cat} | {title} | {s} | {d} | **{v}**{u} | {f} | {b} | {c} | {p} | {doc} | {tx} |".format(
            id=r["id"], cat=r["cat"], title=r["title"], s=short(s), d=short(a.get("direct")),
            v=a.get("verdict"), u=" (unstable)" if a.get("direct_unstable") else "", f=", ".join(a.get("fields", [])),
            b=r["arms"].get("B", {}).get("verdict", "-"), c=r["arms"].get("C", {}).get("verdict", "-"),
            p=r["predict"], doc=r.get("doc_class", ""), tx=tx))
    L += ["", "Documentation classes: " + "; ".join(f"**{k}** = {v}" for k, v in DOC_LINES.items()), ""]
    return "\n".join(L)


def main():
    prereg = json.load(open(os.path.join(ROOT, "prereg.json")))
    files = {a: os.path.join(ROOT, "data", f"direct_{a}.jsonl") for a in "ABC"}
    rows = build(files, os.path.join(ROOT, "data", "studionet.jsonl"), prereg)
    S = summarize(rows)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "matrix.json"), "w") as f:
        json.dump({"summary": S, "rows": rows}, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(os.path.join(ROOT, "results", "MATRIX.md"), "w") as f:
        f.write(markdown(rows, S))
    print(json.dumps(S, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
