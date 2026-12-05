#!/usr/bin/env python3
"""Grade the fix-it lab: run all 12 exercise tests and print which ones you have solved.

    python grade.py                 grade your own files in exercises/NN-*/
    python grade.py 04              grade one exercise (with its test output)
    python grade.py --solutions     grade the reference fixes instead (should print 12/12)
    python grade.py --rules off     plain Direct Mode, without the lab's GenVM rules
    python grade.py --json out.json also write the results as JSON

Run it with the Python that has genlayer-test 0.29.2 installed (see README.md).
"""
import argparse
import json
import re
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXERCISES = os.path.join(HERE, "exercises")


def exercises():
    return sorted(d for d in os.listdir(EXERCISES) if d[:2].isdigit() and os.path.isdir(os.path.join(EXERCISES, d)))


def run_one(folder, solutions, rules, show):
    fd, out = tempfile.mkstemp(suffix=".jsonl")
    os.close(fd)
    env = dict(os.environ, FIL_RESULTS=out, FIL_TARGET="solution" if solutions else "workspace", FIL_RULES=rules)
    cmd = [sys.executable, "-m", "pytest", os.path.join("exercises", folder)]
    if not show:
        cmd += ["-q", "--no-header", "-p", "no:warnings"]
    p = subprocess.run(cmd, cwd=HERE, env=env, capture_output=not show, text=True)
    recs = [json.loads(line) for line in open(out) if line.strip()]
    os.unlink(out)
    if not recs:
        tail = (p.stdout or "")[-400:] + (p.stderr or "")[-400:] if not show else ""
        return {"exercise": folder, "solved": False, "error": "the test did not run: " + " ".join(tail.split())[-300:]}
    ok = all(r["outcome"] == "passed" for r in recs)
    err = next((r["error"] for r in recs if r["outcome"] != "passed"), None)
    if err:
        err = re.sub(r" at 0x[0-9a-f]+", "", err)  # object ids change on every run
    return {"exercise": folder, "solved": ok, "error": err}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="?", help="exercise number, e.g. 04")
    ap.add_argument("--solutions", action="store_true")
    ap.add_argument("--rules", choices=["on", "off"], default="on")
    ap.add_argument("--json")
    a = ap.parse_args()

    names = exercises()
    if a.only:
        names = [n for n in names if n.startswith(a.only.zfill(2))]
        if not names:
            sys.exit(f"no exercise {a.only}")
    results = [run_one(n, a.solutions, a.rules, show=bool(a.only)) for n in names]

    what = "reference fixes" if a.solutions else "your files"
    print(f"\nFix-it lab: {what}, GenVM rules {a.rules}\n")
    for r in results:
        mark = "solved " if r["solved"] else "not yet"
        line = f"  [{mark}] {r['exercise']}"
        if not r["solved"] and r["error"]:
            line += f"\n            {r['error'][:160]}"
        print(line)
    solved = sum(r["solved"] for r in results)
    print(f"\n{solved}/{len(results)} solved")
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"target": "solution" if a.solutions else "workspace", "rules": a.rules,
                       "solved": solved, "total": len(results), "results": results}, f, indent=1, sort_keys=True)
            f.write("\n")


if __name__ == "__main__":
    main()
