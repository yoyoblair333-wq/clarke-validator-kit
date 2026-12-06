"""Recompute every table and verdict from data/records (standard library only).

    python3 -I scripts/summarize.py          # writes results/summary.json and results/tables.md
verify.py imports build() and checks the committed files equal a fresh recomputation.
"""
import collections
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import compare as C  # noqa: E402

REC = os.path.join(ROOT, "data", "records")
BUCKETS = ("no appeal", "single appeal", "chained (2+ appeals)")


def load(name):
    out = []
    for line in gzip.open(os.path.join(REC, name + ".jsonl.gz"), "rt"):
        line = line.rstrip("\n")
        out.append((line, json.loads(line)))
    return out


def evaluate(rows, outcome_key):
    """Per-record evaluation. Withheld records count as diverging (class reported privately)."""
    ev = []
    for line, rec in rows:
        if "withheld" in rec:
            ev.append({"withheld": True, "bucket": rec["bucket"], "valid": rec["protocol_valid"],
                       "outcome": "withheld", "line_sha256": rec["withheld"]})
            continue
        cmp = C.compare(rec)
        e = {"withheld": False, "bucket": C.bucket(rec["path"]), "valid": C.protocol_valid(rec["path"]),
             "replay_origin": C.replay_origin(rec["path"]), "signature": C.signature(rec["path"]),
             "outcome": cmp[outcome_key], "fields": cmp.get("fields", {}), "rec": rec, "cmp": cmp,
             "line_sha256": hashlib.sha256(line.encode()).hexdigest()}
        if cmp[outcome_key] not in ("agree",):
            e["classes"] = C.root_classes(rec, cmp)
        ev.append(e)
    return ev


def bucket_table(ev):
    t = {}
    for scope in ("all paths", "protocol-valid paths"):
        rows = {}
        for b in BUCKETS + ("replay-origin (public records)",):
            sel = [e for e in ev if (scope == "all paths" or e["valid"])
                   and ((b == "replay-origin (public records)" and not e["withheld"] and e["replay_origin"]) or e["bucket"] == b)]
            c = collections.Counter(e["outcome"] for e in sel)
            rows[b] = {"paths": len(sel), "agree": c.get("agree", 0), "diverge": c.get("diverge", 0),
                       "withheld (private report)": c.get("withheld", 0),
                       "errors": c.get("studio_error", 0) + c.get("sim_error", 0)}
        t[scope] = rows
    return t


def class_table(ev):
    out = collections.defaultdict(lambda: {"paths (all)": 0, "paths (protocol-valid)": 0})
    for e in ev:
        for k in (e.get("classes") or {}):
            out[k]["paths (all)"] += 1
            if e["valid"]:
                out[k]["paths (protocol-valid)"] += 1
    return {k: out[k] for k in sorted(out)}


def signature_table(ev):
    out = collections.defaultdict(collections.Counter)
    for e in ev:
        if e["withheld"]:
            continue
        out[e["signature"]]["paths"] += 1
        out[e["signature"]][e["outcome"]] += 1
        out[e["signature"]]["protocol_valid"] += int(e["valid"])
    return {k: dict(v) for k, v in sorted(out.items())}


def field_counts(ev):
    c = collections.Counter()
    n = 0
    for e in ev:
        if e["withheld"] or "fields" not in e or not e["fields"]:
            continue
        n += 1
        for f, ok in e["fields"].items():
            if not ok:
                c[f] += 1
    return {"public records compared": n, "disagreeing records by field": dict(sorted(c.items()))}


def build():
    s = {}
    runs = {}
    for name in ("main_registered", "main_A2", "funders_registered", "funders_A2", "replay_registered", "replay_A2",
                 "br1_registered", "br1fix_registered"):
        runs[name] = load(name)
    reg = evaluate(runs["main_registered"], "outcome")
    amd = evaluate(runs["main_A2"], "outcome_A3")
    s["paths"] = {"main": len(reg), "withheld (private report)": sum(e["withheld"] for e in reg),
                  "protocol-valid": sum(e["valid"] for e in reg)}
    s["main, registered mapping and rule"] = {"buckets": bucket_table(reg), "fields": field_counts(reg),
                                               "classes": class_table(reg)}
    s["main, amendments A2+A3"] = {"buckets": bucket_table(amd), "fields": field_counts(amd), "classes": class_table(amd)}
    s["signatures, amendments A2+A3"] = signature_table(amd)

    def h1(ev):
        single = [e for e in ev if e["bucket"] == "single appeal"]
        ok = sum(e["outcome"] == "agree" for e in single)
        return {"single-appeal paths": len(single), "agree": ok,
                "verdict": "supported" if ok == len(single) else "not supported"}

    def h2(ev):
        chained = [e for e in ev if e["bucket"] == "chained (2+ appeals)" and e["outcome"] != "agree"]
        replay = [e for e in ev if not e["withheld"] and e.get("replay_origin") and e["outcome"] != "agree"]
        return {"chained paths not agreeing": len(chained), "replay-origin public paths not agreeing": len(replay),
                "verdict": "supported" if chained or replay else "not supported"}
    s["H1"] = {"registered": h1(reg), "amended (A2+A3)": h1(amd)}
    s["H2"] = {"registered": h2(reg), "amended (A2+A3)": h2(amd)}
    p1 = [e for e in reg if not e["withheld"] and e["signature"] == "VA->VA+"]
    s["P1 (BR1 signature VA->VA+ diverges on F3)"] = {
        "paths": len(p1), "F3 differs": sum(not e["fields"].get("F3", True) for e in p1),
        "values": sorted({(d["sim"], d["studio"]) for e in p1 for d in e["cmp"]["diffs"].get("F3", [])})}
    p2 = [e for e in amd if not e["withheld"] and e["replay_origin"] and "C2" in (e.get("classes") or {})]
    s["P2 (replay-origin jury success: Studio pays the overturned replay)"] = {
        "public replay-origin paths with class C2": len(p2)}

    # negative controls
    second = json.load(open(os.path.join(ROOT, "data", "nc1_second_run_line_hashes.json")))["line_sha256"]
    first = [e["line_sha256"] for e in reg]
    s["NC1 determinism"] = {"records": len(first), "identical line hashes": sum(a == b for a, b in zip(first, second)),
                            "pass": first == second}
    b0 = evaluate(runs["br1_registered"], "outcome")[0]
    b1 = evaluate(runs["br1fix_registered"], "outcome")[0]
    s["NC2 wrong bond surfaces"] = {
        "unpatched F3": b0["cmp"]["diffs"].get("F3"), "patched F3 agrees": b1["fields"]["F3"],
        "pass": (not b0["fields"]["F3"]) and b1["fields"]["F3"]}
    na = [e for e in reg if e["bucket"] == "no appeal"]
    s["NC3 no-appeal paths"] = {"paths": len(na),
                                "agree on every field incl. F5": sum(all(e["fields"].values()) for e in na if not e["withheld"]),
                                "pass": all((not e["withheld"]) and all(e["fields"].values()) for e in na)}
    # sanity
    pub = [e for e in reg if not e["withheld"]]
    s["conservation (public records, main registered)"] = {
        "records": len(pub),
        "Studio identity holds": sum(bool(C.studio_conservation(e["rec"]["studio"])) for e in pub),
        "simulator identity holds": sum(C.sim_conservation(e["rec"]["sim"]) for e in pub)}
    s["F5 deposit quote (secondary)"] = {"public records": len(pub), "agree": sum(e["fields"].get("F5", False) for e in pub)}
    s["F8 stake (simulator only)"] = {
        "public records with validator stake burns": sum(e["cmp"]["stake"]["burned"] > 0 for e in pub),
        "public records with slashes": sum(e["cmp"]["stake"]["slashed"] > 0 for e in pub)}
    s["Studio or simulator exceptions"] = {"main registered": sum(e["outcome"] in ("studio_error", "sim_error") for e in reg),
                                           "main A2": sum(e["outcome"] in ("studio_error", "sim_error") for e in amd)}
    # variants
    by_path = {json.dumps(e["rec"]["path"]): e["outcome"] for e in amd if not e["withheld"]}
    fv = evaluate(runs["funders_A2"], "outcome_A3")
    fpub = [e for e in fv if not e["withheld"]]
    s["funder variant (A2+A3)"] = {
        "paths": len(fv), "withheld": len(fv) - len(fpub),
        "outcome differs from the one-appellant run": sum(by_path.get(json.dumps(e["rec"]["path"])) != e["outcome"] for e in fpub),
        "per-address F6 differs while bonds, payouts and burns agree": sum(
            e["fields"].get("F2") and e["fields"].get("F3") and e["fields"].get("F7b") and not e["fields"].get("F6") for e in fpub),
        "buckets": bucket_table(fv)["all paths"]}
    rv = evaluate(runs["replay_A2"], "outcome_A3")
    s["replay-origin variant (A2+A3)"] = [
        {"withheld": True} if e["withheld"] else
        {"path": C.signature(e["rec"]["path"]), "outcome": e["outcome"], "classes": e.get("classes", {})} for e in rv]
    cal = json.load(open(os.path.join(ROOT, "results", "calibration.json")))
    s["calibration gate"] = {"gate": cal["gate"], "studio tests pass": sum(x["result"] == "pass" for x in cal["studio_tests"]),
                             "adapter vectors pass": sum(x["ok"] for x in cal["adapter_vectors"])}
    return s


def tables_md(s):
    L = ["# Tables (written by scripts/summarize.py from data/records; do not edit)", ""]
    for key in ("main, registered mapping and rule", "main, amendments A2+A3"):
        L += [f"## {key}", "", "| scope | bucket | paths | agree | diverge | withheld (private report) | errors |", "|---|---|---:|---:|---:|---:|---:|"]
        for scope, rows in s[key]["buckets"].items():
            for b, r in rows.items():
                L.append(f"| {scope} | {b} | {r['paths']} | {r['agree']} | {r['diverge']} | {r['withheld (private report)']} | {r['errors']} |")
        L += ["", "Disagreeing public records by field: " + ", ".join(f"{k} {v}" for k, v in s[key]["fields"]["disagreeing records by field"].items()), ""]
        L += ["| class | paths (all) | paths (protocol-valid) |", "|---|---:|---:|"]
        for k, v in s[key]["classes"].items():
            L.append(f"| {k} | {v['paths (all)']} | {v['paths (protocol-valid)']} |")
        L.append("")
    L += ["## Per appeal signature (public records, amendments A2+A3)", "",
          "| signature | paths | protocol-valid | agree | diverge |", "|---|---:|---:|---:|---:|"]
    for sig, v in s["signatures, amendments A2+A3"].items():
        L.append(f"| `{sig}` | {v.get('paths', 0)} | {v.get('protocol_valid', 0)} | {v.get('agree', 0)} | {v.get('diverge', 0)} |")
    L.append("")
    return "\n".join(L) + "\n"


def main():
    s = build()
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    json.dump(s, open(os.path.join(ROOT, "results", "summary.json"), "w"), indent=1, sort_keys=True, default=list)
    open(os.path.join(ROOT, "results", "tables.md"), "w").write(tables_md(s))
    print(json.dumps({k: s[k] for k in ("H1", "H2", "NC1 determinism", "NC2 wrong bond surfaces", "NC3 no-appeal paths",
                                        "paths", "funder variant (A2+A3)")}, indent=1, default=list)[:4000])


if __name__ == "__main__":
    main()
