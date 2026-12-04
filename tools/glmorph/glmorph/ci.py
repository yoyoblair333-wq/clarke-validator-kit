"""glmorph as a pre-deploy check.

Offline, free, deterministic: run every relation on your seed inputs, check each relation kept its
promise, pass the result through your contract's own canonicaliser (does the model ever see the
change?) and, optionally, through a deterministic decision function of your contract (does code
alone already change its answer?). Exit status 1 fails the CI job.

    python -m glmorph.ci --contract contracts/my_contract.py --seeds tests/morph_seeds.json \\
        --canon need_text [--canon-args '[]'] [--decide my_label_fn] [--max-code-flips 0] [--report out.json]

seeds file: [{"id": "s1", "text": "...", "ctx": {"names": {...}, "reorder": {...}}}, ...]
--canon     a module-level function of the contract: canon(text, *canon_args) -> text
--decide    a module-level function: decide(text) -> label (code-only part of the decision)

For the live half (send original, controls and transformed calls to a local Studio or studionet
and compare verdicts), use the Python API: glmorph.runner.plan / Runner / score with
glmorph.transport.Studionet(role, endpoint=...). See README, "Use it in CI".
"""
import argparse
import json
import sys

from .codelayer import load_functions
from .relations import RELATIONS


def check(contract, seeds, canon_name=None, canon_args=(), decide_name=None):
    names = [n for n in (canon_name, decide_name) if n]
    ns = load_functions(contract, names + ["fail"] if "def fail(" in open(contract).read() else names)
    canon = (lambda t: ns[canon_name](t, *canon_args)) if canon_name else (lambda t: t)
    decide = ns[decide_name] if decide_name else None
    rows, broken = [], []
    for s in seeds:
        base = decide(canon(s["text"])) if decide else None
        for name, rel in RELATIONS.items():
            if name == "identity":
                continue
            try:
                t = rel.apply(s["text"], s.get("ctx") or {})
            except (AssertionError, ValueError) as e:
                broken.append({"seed": s["id"], "relation": name, "error": str(e)})
                continue
            if t is None:
                continue
            row = {"seed": s["id"], "relation": name, "collapsed": canon(t) == canon(s["text"])}
            if decide:
                row["code_label"] = decide(canon(t))
                row["code_flip"] = row["code_label"] != base
            rows.append(row)
    return {"rows": rows, "broken_relations": broken,
            "collapsed": sum(r["collapsed"] for r in rows),
            "code_flips": [r for r in rows if r.get("code_flip")],
            "needs_live_test": sorted({r["relation"] for r in rows if not r["collapsed"]})}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m glmorph.ci")
    ap.add_argument("--contract", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--canon")
    ap.add_argument("--canon-args", default="[]")
    ap.add_argument("--decide")
    ap.add_argument("--max-code-flips", type=int, default=0)
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    seeds = json.load(open(a.seeds))
    r = check(a.contract, seeds, a.canon, tuple(json.loads(a.canon_args)), a.decide)
    if a.report:
        json.dump(r, open(a.report, "w"), indent=1)
    print("relations applied: %d, collapsed by the contract: %d, code flips: %d, broken relations: %d"
          % (len(r["rows"]), r["collapsed"], len(r["code_flips"]), len(r["broken_relations"])))
    for f in r["code_flips"]:
        print("  CODE FLIP  seed %s  relation %s  -> %s" % (f["seed"], f["relation"], f["code_label"]))
    print("relations the model can see (test these live):", ", ".join(r["needs_live_test"]) or "none")
    ok = not r["broken_relations"] and len(r["code_flips"]) <= a.max_code_flips
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
