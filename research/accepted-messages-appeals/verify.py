#!/usr/bin/env python3
"""Check this study end to end from its committed files. Python 3.10+ standard library only.

    python3 verify.py

1. glonce unit tests and receiver replays (tests/test_glonce.py) pass.
2. contracts/sink.py embeds glonce/glonce.py verbatim.
3. Every number in results/summary.json is recomputed from data/ and matches.
4. Every parent in data/runs.json is in data/txlog.jsonl, has its raw record, and every child
   hash it lists has a raw record; all hashes are well-formed.
5. The Python mirror of the Sink replays the on-chain log to the contract's own counters.
6. The headline claims in README.md (results/headline.json) match the recomputed summary.
7. MANIFEST.sha256 matches every listed file.
"""
import hashlib
import io
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))


def main():
    # 1
    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), pattern="test_glonce.py")
    buf = io.StringIO()
    r = unittest.TextTestRunner(stream=buf, verbosity=0).run(suite)
    check("glonce unit tests", r.wasSuccessful() and r.testsRun >= 16, f"{r.testsRun} tests")
    # 2
    lib = open(os.path.join(ROOT, "glonce", "glonce.py")).read()
    sink = open(os.path.join(ROOT, "contracts", "sink.py")).read()
    cut = lambda s: s[s.index("# GLONCE-BEGIN"):s.index("# GLONCE-END")]  # noqa: E731
    check("sink.py embeds glonce verbatim", cut(lib) == cut(sink))
    # 3
    import analyze
    runs, sink_state, emitter, events, rows = analyze.analyze(ROOT)
    s = analyze.summarize(rows, sink_state, events, emitter)
    s["rows"] = rows
    s["contracts"] = runs["contracts"]
    s["sender"] = runs.get("sender")
    saved = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    fresh = json.loads(json.dumps(s, sort_keys=True))
    check("summary.json recomputed from raw data", fresh == saved)
    # 4
    hx = re.compile(r"^0x[0-9a-f]{64}$")
    txlog = [json.loads(x) for x in open(os.path.join(ROOT, "data", "txlog.jsonl"))]
    logged = {t["hash"] for t in txlog}
    ps = [p for p in runs["parents"] if "final_status" in p]
    ok = all(p["tx"] in logged and analyze.jexists(os.path.join(ROOT, "data", "raw", f"parent_{p['tx']}.json"))
             for p in ps)
    check("every parent logged and recorded", ok, f"{len(ps)} parents, {len(txlog)} txlog lines")
    kids = [h for row in rows for h in row["children_hashes"]]
    ok = all(analyze.jexists(os.path.join(ROOT, "data", "raw", "children", f"{h}.json")) for h in kids)
    check("every child recorded", ok, f"{len(kids)} children")
    check("hashes well-formed", all(hx.match(h) for h in list(logged) + kids))
    # 5
    check("Python mirror reproduces the Sink's counters", s["receivers"]["mirror_matches_contract"])
    # 6
    hp = os.path.join(ROOT, "results", "headline.json")
    if os.path.exists(hp):
        head = json.load(open(hp))
        bad = []
        for k, v in head.items():
            cur = s
            for part in k.split("."):
                cur = cur[int(part)] if isinstance(cur, list) else cur[part]
            if cur != v:
                bad.append(k)
        check("README headline numbers match", not bad, ", ".join(bad) or f"{len(head)} values")
    else:
        check("README headline numbers match", False, "results/headline.json missing")
    # 7
    mp = os.path.join(ROOT, "MANIFEST.sha256")
    bad, n = [], 0
    for ln in open(mp):
        if not ln.strip():
            continue
        h, name = ln.strip().split("  ", 1)
        n += 1
        fp = os.path.join(ROOT, name)
        if not os.path.exists(fp) or hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
            bad.append(name)
    check("MANIFEST.sha256", not bad, ", ".join(bad[:5]) or f"{n} files")
    failed = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks pass")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
