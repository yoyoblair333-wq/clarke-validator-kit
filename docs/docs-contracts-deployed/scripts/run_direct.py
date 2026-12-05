#!/usr/bin/env python3
"""Direct Mode arm: every block (complete: as written; fragments: W2), controls and corrections,
each in a fresh child process (300 s timeout, 5 GiB address-space cap).

    python3 -I scripts/run_direct.py --py <venv with genlayer-test 0.29.2>/bin/python \
        [--set blocks|corrections] [--work /tmp/dcd/work] [--out data/direct.jsonl]
"""
import argparse
import json
import os
import resource
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def _limits():
    lim = 5 * 1024 ** 3
    resource.setrlimit(resource.RLIMIT_AS, (lim, lim))


def run(py, case, path):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHASHSEED",)}
    try:
        p = subprocess.run([py, os.path.join(HERE, "direct_block.py"), json.dumps(case), path], capture_output=True,
                           text=True, timeout=300, env=env, preexec_fn=_limits)
    except subprocess.TimeoutExpired:
        return {"id": case["id"], "timeout": True}
    for line in p.stdout.splitlines():
        if line.startswith("@@DCD@@"):
            return json.loads(line[7:])
    return {"id": case["id"], "crash": True, "rc": p.returncode, "stderr_tail": p.stderr[-1200:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--py", required=True)
    ap.add_argument("--set", default="blocks")
    ap.add_argument("--work", default="/tmp/dcd/work")
    ap.add_argument("--out")
    a = ap.parse_args()
    C = common.load_cases()
    out = a.out or os.path.join(common.ROOT, "data", "direct.jsonl" if a.set == "blocks" else "direct_corrections.jsonl")
    wd = os.path.join(a.work, "direct", a.set)
    os.makedirs(wd, exist_ok=True)
    jobs = []
    if a.set == "blocks":
        for c in C["cases"]:
            t = common.block_text(c["id"])
            jobs.append((c, "as_written" if c["kind"] == "complete" else "w2",
                         t if c["kind"] == "complete" else common.wrap(t, C["w2_prefix"])))
        b14 = next(c for c in C["cases"] if c["id"] == "B14")
        for f, var in (("NC1_known_good_storage.py", "NC1"), ("NC2_planted_syntax_error.py", "NC2")):
            jobs.append((dict(b14, id=var), "control", open(os.path.join(common.ROOT, "controls", f)).read()))
    else:
        d = os.path.join(common.ROOT, "corrections")
        for f in sorted(os.listdir(d)):
            if not f.endswith(".py"):
                continue
            c = next(x for x in C["cases"] if x["id"] == f[:-3])
            t = open(os.path.join(d, f)).read()
            jobs.append((c, "corrected" if c["kind"] == "complete" else "corrected_w2",
                         t if c["kind"] == "complete" else common.wrap(t, C["w2_prefix"])))
    with open(out, "w") as fo:
        for c, variant, text in jobs:
            path = os.path.join(wd, f"{c['id']}_{variant}.py")
            open(path, "w").write(text)
            r = run(a.py, c, path)
            r["variant"] = variant
            fo.write(json.dumps(r, sort_keys=True) + "\n")
            fo.flush()
            d = r.get("deploy") or {}
            print(c["id"], variant, "deploy", d.get("ok"), d.get("exc", ""), [s.get("pass") for s in r.get("steps", [])],
                  flush=True)


if __name__ == "__main__":
    main()
