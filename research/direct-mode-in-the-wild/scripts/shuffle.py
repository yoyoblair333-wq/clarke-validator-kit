"""Negative controls NC2 (shuffled method bodies) and NC3 (identity round trip), PREREGISTRATION.md section 8.

Every method of every contract class in the 2,717 parseable sources has its body replaced: NC2 with a body
drawn from the pooled bodies of all sources (one permutation, random.Random(4402)), NC3 with its own body.
Names, decorators and signatures stay. The rewritten module is ast.unparse()d and scanned again by both the
frozen and the amended detectors. Writes data/shuffle.json: flagged-source sets per rule for the original,
NC3 and NC2 runs, as sorted label lists.
"""
import ast
import csv
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import detectors  # noqa: E402
import detectors_a1  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
sys.setrecursionlimit(20000)


def methods(tree):
    out = []
    for c in ast.walk(tree):
        if isinstance(c, ast.ClassDef) and detectors.is_contract_class(c):
            for st in c.body:
                if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(st)
    return out


def run(trees, mods):
    flagged = {m.__name__: {} for m in mods}
    for lab, tree in trees:
        try:
            src = ast.unparse(tree)
        except Exception:
            continue
        for m in mods:
            try:
                rules = m.rules_hit(src)
            except Exception:
                continue
            for r in rules:
                flagged[m.__name__].setdefault(r, []).append(lab)
    return flagged


def main():
    S = [r for r in csv.DictReader(open(os.path.join(ROOT, "data", "sources.csv"))) if r["parses"] == "1"]
    parsed = []
    for r in S:
        parsed.append((r["label"], ast.parse(open(os.path.join(RAW, "sources", r["key"] + ".py"), encoding="utf-8", errors="replace").read())))
    pool = [m.body for _, t in parsed for m in methods(t)]
    perm = list(range(len(pool)))
    random.Random(4402).shuffle(perm)
    out = {"n_methods": len(pool)}
    # NC3: identity (bodies untouched, round trip through unparse)
    out["nc3"] = run(parsed, [detectors, detectors_a1])
    # NC2: shuffled bodies
    i = 0
    for _, t in parsed:
        for m in methods(t):
            m.body = pool[perm[i]]
            i += 1
    out["nc2"] = run(parsed, [detectors, detectors_a1])
    for k in ("nc2", "nc3"):
        for v in out[k].values():
            for r in v:
                v[r] = sorted(v[r])
    json.dump(out, open(os.path.join(ROOT, "data", "shuffle.json"), "w"), indent=0, sort_keys=True)
    print("methods", len(pool))


if __name__ == "__main__":
    main()
