#!/usr/bin/env python3
"""Negative controls for verify.py: each mutation of a copy of this folder must
make verify.py fail, and fail on the check it targets. Standard library only.

    python3 negative_controls.py [--papers DIR]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def mutate_quote(L):
    c = next(c for c in L["claims"] if c["type"] == "theorem")
    c["quote"] = c["quote"].replace("Theorem", "Teorem", 1)


def mutate_page(L):
    c = next(c for c in L["claims"] if c["type"] == "number")
    c["anchor"]["page"] += 1


def mutate_cycle(L):
    by = {c["id"]: c for c in L["claims"]}
    by["P1:Theorem:S1.2"]["depends_on"].append("P1:Proposition:S1.3")


def mutate_link_target(L):
    c = next(c for c in L["claims"] if c["checks"])
    c["checks"][0]["target"] = "P9.DOES.NOT.EXIST"


def mutate_link_commit(L):
    c = next(c for c in L["claims"] if c["checks"])
    c["checks"][0]["commit"] = "0" * 40


def mutate_status(L):
    c = next(c for c in L["claims"] if c["check_status"] == "unchecked")
    c["check_status"] = "checked"


def mutate_schema(L):
    L["claims"][0]["type"] = "lemma-ish"


CASES = [("quote altered", mutate_quote, "4_anchors"), ("page off by one", mutate_page, "4_anchors"),
         ("dependency cycle added", mutate_cycle, "5_dependency_graph"),
         ("link target renamed", mutate_link_target, "6_links"), ("link commit unknown", mutate_link_commit, "6_links"),
         ("status without link", mutate_status, "7_status_links"), ("type outside schema enum", mutate_schema, "1_schema")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default=os.path.join(HERE, "papers"))
    args = ap.parse_args()
    rows = []
    for name, fn, expect in CASES:
        tmp = tempfile.mkdtemp()
        dst = os.path.join(tmp, "claims-ledger")
        shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("papers", "__pycache__"))
        L = json.load(open(os.path.join(dst, "ledger.json"), encoding="utf-8"))
        fn(L)
        json.dump(L, open(os.path.join(dst, "ledger.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        env = dict(os.environ, LEDGER_GIT_CWD=HERE)
        r = subprocess.run([sys.executable, os.path.join(dst, "verify.py"), "--papers", os.path.abspath(args.papers)],
                           capture_output=True, text=True, env=env)
        res = json.load(open(os.path.join(dst, "verify_results.json")))["checks"]
        caught = r.returncode != 0 and not res.get(expect, {}).get("pass", True)
        rows.append({"mutation": name, "expected_failing_check": expect, "verify_exit": r.returncode, "caught": caught})
        print(f"[{'CAUGHT' if caught else 'MISSED'}] {name} -> {expect}")
        shutil.rmtree(tmp)
    with open(os.path.join(HERE, "completeness", "negative_controls.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
        f.write("\n")
    ok = all(r["caught"] for r in rows)
    print(f"{sum(r['caught'] for r in rows)}/{len(rows)} mutations caught")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
