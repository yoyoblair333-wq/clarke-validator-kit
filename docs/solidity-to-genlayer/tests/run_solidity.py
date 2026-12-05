#!/usr/bin/env python3
"""Compile and execute the Solidity side of the guide.

    python3 tests/run_solidity.py

1. Every file in solidity/*.sol must compile with solc 0.8.28 (pinned by path and sha256).
2. solidity/negative/ViewWrites.sol must NOT compile (pattern 17's negative control).
3. `forge test` runs solidity/test/Expectations.t.sol, which executes the Solidity
   behaviour each pattern contrasts with.
Output: data/solidity_results.json. Paths can be overridden with S2G_SOLC and S2G_FORGE.
"""
import glob
import hashlib
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOL = os.path.join(ROOT, "solidity")
SOLC = os.environ.get("S2G_SOLC", os.path.expanduser("~/.svm/0.8.28/solc-0.8.28"))
FORGE = os.environ.get("S2G_FORGE", os.path.expanduser("~/.foundry/bin/forge"))


def sha256(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def run(cmd, cwd=SOL):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def main():
    out = {"solc": {"path_basename": os.path.basename(SOLC), "sha256": sha256(SOLC),
                    "version": run([SOLC, "--version"])[1].strip().splitlines()[-1]},
           "forge_version": run([FORGE, "--version"])[1].strip().splitlines()[0],
           "compile": {}, "negative": {}, "forge": {}}
    for f in sorted(glob.glob(os.path.join(SOL, "*.sol"))):
        rc, _, err = run([SOLC, "--bin", os.path.basename(f)])
        out["compile"][os.path.basename(f)] = {"ok": rc == 0, "sha256": sha256(f),
                                               "errors": [ln for ln in err.splitlines() if ln.startswith("Error")]}
    neg = os.path.join(SOL, "negative", "ViewWrites.sol")
    rc, _, err = run([SOLC, "--bin", os.path.basename(neg)], cwd=os.path.dirname(neg))
    out["negative"]["ViewWrites.sol"] = {"compiled": rc == 0, "sha256": sha256(neg),
                                         "errors": [ln for ln in err.splitlines() if ln.startswith(("Error", "TypeError"))]}
    rc, so, se = run([FORGE, "test", "--json", "--offline"])
    m = re.search(r"\{.*\}\s*$", so, re.S)
    res = json.loads(m.group(0)) if m else {}
    for suite, body in res.items():
        for name, t in (body.get("test_results") or {}).items():
            out["forge"][name.split("(")[0]] = {"status": t.get("status"), "reason": t.get("reason"),
                                                "suite": suite.split(":")[-1]}
    out["forge_exit_code"] = rc
    with open(os.path.join(ROOT, "data", "solidity_results.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    ok = all(v["ok"] for v in out["compile"].values()) and not out["negative"]["ViewWrites.sol"]["compiled"] \
        and out["forge"] and all(v["status"] == "Success" for v in out["forge"].values())
    print(json.dumps({"compiled": sum(v["ok"] for v in out["compile"].values()), "files": len(out["compile"]),
                      "negative_refused": not out["negative"]["ViewWrites.sol"]["compiled"],
                      "forge_passed": sum(v["status"] == "Success" for v in out["forge"].values()),
                      "forge_tests": len(out["forge"])}))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
