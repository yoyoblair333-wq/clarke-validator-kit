#!/usr/bin/env python3
"""Run every pre-registered case in genlayer-test Direct Mode, twice, per arm.

    python3 harness/run_direct.py A        # genlayer-test 0.29.2, runner 1jb45aa8 (= studionet's)
    python3 harness/run_direct.py B        # genlayer-test @ aa8f27f (0.30.0-rc.2), runner 1zr6nqk5 (v0.3 SDK)
    python3 harness/run_direct.py C        # genlayer-test 0.30.2 from PyPI, runner 1zr6nqk5
    python3 harness/run_direct.py A --cases ROLL01,ROLL02 --out data/repro_direct_A.jsonl

Each run is a fresh child process (fresh interpreter, no PYTHONHASHSEED set, address
space capped at 5 GiB, 300 s timeout), exactly as a test process would start.
Output: data/direct_<arm>.jsonl, one line per (case, run).
Interpreters and caches are taken from DMF_<ARM>_PY / DMF_<ARM>_HOME / DMF_PREBUILT
(defaults under /tmp/dmf, see README "Reproduce").
"""
import argparse
import json
import os
import resource
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
S = os.environ.get("DMF_SCRATCH", "/tmp/dmf")
ARMS = {
    "A": dict(py=os.environ.get("DMF_A_PY", f"{S}/venv29/bin/python"), home=os.environ.get("DMF_A_HOME", f"{S}/home29"),
              contracts="v02", prebuilt=None, label="genlayer-test 0.29.2 (PyPI)", runner_key="runner_v02"),
    "B": dict(py=os.environ.get("DMF_B_PY", f"{S}/venv/bin/python"), home=os.environ.get("DMF_B_HOME", f"{S}/home3"),
              contracts="v03", prebuilt=os.environ.get("DMF_PREBUILT", f"{S}/prebuilt"),
              label="genlayer-test aa8f27f (0.30.0-rc.2)", runner_key="runner_v03"),
    "C": dict(py=os.environ.get("DMF_C_PY", f"{S}/venv302/bin/python"), home=os.environ.get("DMF_C_HOME", f"{S}/home302"),
              contracts="v03", prebuilt=os.environ.get("DMF_PREBUILT", f"{S}/prebuilt"),
              label="genlayer-test 0.30.2 (PyPI)", runner_key="runner_v03"),
}
LICENSE = os.environ.get("DMF_LICENSE", "/tmp/r3ideas/genvm/LICENSE")


def _limits():
    lim = 5 * 1024 ** 3
    resource.setrlimit(resource.RLIMIT_AS, (lim, lim))


CONTRACTS_ROOT = [os.path.join(ROOT, "contracts")]


def run_one(arm, case, prereg, run_no):
    a = ARMS[arm]
    path = os.path.join(CONTRACTS_ROOT[0], a["contracts"], case["id"] + ".py")
    if not os.path.exists(path):
        return {"case": case["id"], "arm": arm, "run": run_no, "outcome": "not_applicable",
                "note": "case has no translation for this SDK layout"}
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHASHSEED", "GENVM_PREBUILT_DIR", "GENVM_VERSION")}
    env["HOME"] = a["home"]
    os.makedirs(a["home"], exist_ok=True)
    if a["prebuilt"]:
        env["GENVM_PREBUILT_DIR"] = a["prebuilt"]
    c = dict(case, web_url=prereg["web_url"])
    t0 = time.time()
    try:
        p = subprocess.run([a["py"], os.path.join(HERE, "direct_case.py"), json.dumps(c), path, LICENSE],
                           capture_output=True, text=True, timeout=300, preexec_fn=_limits, env=env,
                           stdin=subprocess.DEVNULL)
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith("@@DMF@@")]
        if lines:
            r = json.loads(lines[-1][len("@@DMF@@"):])
        else:
            r = {"case": case["id"], "outcome": "host_crash", "returncode": p.returncode,
                 "stderr_tail": p.stderr[-1500:]}
    except subprocess.TimeoutExpired:
        r = {"case": case["id"], "outcome": "host_timeout"}
    r.update(arm=arm, run=run_no, wall_s=round(time.time() - t0, 2), gltest=a["label"],
             runner=prereg[a["runner_key"]],
             contract=os.path.relpath(path, ROOT))
    r.pop("gltest_file", None)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arm", choices=sorted(ARMS))
    ap.add_argument("--cases")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--out")
    ap.add_argument("--prereg", default=os.path.join(ROOT, "prereg.json"))
    ap.add_argument("--contracts-root", default=os.path.join(ROOT, "contracts"))
    a = ap.parse_args()
    CONTRACTS_ROOT[0] = os.path.abspath(a.contracts_root)
    prereg = json.load(open(a.prereg))
    want = set(a.cases.split(",")) if a.cases else None
    out = a.out or os.path.join(ROOT, "data", f"direct_{a.arm}.jsonl")
    with open(out, "w") as f:
        for case in prereg["cases"]:
            if want and case["id"] not in want:
                continue
            for run_no in range(1, a.runs + 1):
                r = run_one(a.arm, case, prereg, run_no)
                f.write(json.dumps(r, sort_keys=True) + "\n")
                f.flush()
                v = r.get("value")
                print(f"{a.arm} {case['id']} run{run_no}: {r['outcome']} "
                      f"{(normlib_short(v) if v else r.get('exc_type', ''))} dump={str(r.get('dump'))[:40]!r}", flush=True)
    print("wrote", out)


def normlib_short(v):
    s = json.dumps(v, sort_keys=True)
    return s if len(s) < 80 else s[:77] + "..."


if __name__ == "__main__":
    main()
