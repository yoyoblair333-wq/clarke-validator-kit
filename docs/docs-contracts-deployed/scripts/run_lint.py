#!/usr/bin/env python3
"""Lint arm: `genvm-lint check --json` on every block (complete: as written; fragments: W1 and W2),
plus the corrections and controls. Two linters: the item-27 patched linter (primary) and stock.

    python3 -I scripts/run_lint.py --patched <venv>/bin/genvm-lint --stock genvm-lint \
        --work /tmp/dcd/work [--set corrections] [--out data/lint.jsonl]

GenVM artefacts come from the linter's cache under $HOME (offline); the run records the linter
version and the raw JSON. Output: one JSON line per (block, variant, linter).
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def lint(exe, path):
    p = subprocess.run([exe, "check", "--json", path], capture_output=True, text=True, timeout=600)
    out = p.stdout.strip().splitlines()
    try:
        j = json.loads(out[-1]) if out else None
    except ValueError:
        j = None
    return {"rc": p.returncode, "json": j, "stderr_tail": p.stderr.strip()[-600:]}


def version(exe):
    return subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip()


def targets(which):
    C = common.load_cases()
    if which == "blocks":
        for c in C["cases"]:
            t = common.block_text(c["id"])
            if c["kind"] == "complete":
                yield c["id"], "as_written", t
            else:
                yield c["id"], "w1", common.wrap(t, C["w1_prefix"])
                yield c["id"], "w2", common.wrap(t, C["w2_prefix"])
        for f in sorted(os.listdir(os.path.join(common.ROOT, "controls"))):
            yield f[:3], "control", open(os.path.join(common.ROOT, "controls", f)).read()
    else:
        d = os.path.join(common.ROOT, "corrections")
        for f in sorted(os.listdir(d)):
            if f.endswith(".py"):
                bid = f[:-3]
                t = open(os.path.join(d, f)).read()
                c = next(x for x in C["cases"] if x["id"] == bid)
                yield bid, ("corrected" if c["kind"] == "complete" else "corrected_w2"), (
                    t if c["kind"] == "complete" else common.wrap(t, C["w2_prefix"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--patched", required=True)
    ap.add_argument("--stock", required=True)
    ap.add_argument("--work", default="/tmp/dcd/work")
    ap.add_argument("--set", default="blocks")
    ap.add_argument("--out")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    out = a.out or os.path.join(common.ROOT, "data", "lint.jsonl" if a.set == "blocks" else "lint_corrections.jsonl")
    wd = os.path.join(a.work, "lint", a.set)
    os.makedirs(wd, exist_ok=True)
    vers = {"patched": version(a.patched), "stock": version(a.stock)}
    have = set()
    if os.path.exists(out):  # resumable: keep finished (block, variant, linter) records
        for line in open(out):
            r = json.loads(line)
            have.add((r["id"], r["variant"], r["linter"]))
    jobs = []
    for bid, variant, text in targets(a.set):
        path = os.path.join(wd, f"{bid}_{variant}.py")
        open(path, "w").write(text)
        for name, exe in (("patched", a.patched), ("stock", a.stock)):
            if (bid, variant, name) not in have:
                jobs.append((bid, variant, name, exe, path))

    def one(j):
        bid, variant, name, exe, path = j
        r = lint(exe, path)
        return {"id": bid, "variant": variant, "linter": name, "linter_version": vers[name], **r}

    with open(out, "a") as f, ThreadPoolExecutor(a.workers) as ex:
        for rec in ex.map(one, jobs):
            f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush()
            print(rec["id"], rec["variant"], rec["linter"], (rec["json"] or {}).get("ok"), flush=True)

if __name__ == "__main__":
    main()
