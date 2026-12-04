"""Command line.

    python -m eqsynth compile SPEC.yaml [-o compiled/] [--no-lint]    compile one spec (self-checked)
    python -m eqsynth compile-all [specs/] [-o compiled/]             compile every spec in a folder
    python -m eqsynth check SPEC.yaml                                 validate a spec only
    python -m eqsynth bundle SPEC.yaml... -o contracts/eqsynth_probe.py   the live-study contract
"""
import argparse
import glob
import json
import os
import sys

from . import compiler, spec as S


def main(argv=None):
    ap = argparse.ArgumentParser(prog="eqsynth")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compile")
    c.add_argument("spec")
    c.add_argument("-o", "--out", default="compiled")
    c.add_argument("--no-lint", action="store_true")
    ca = sub.add_parser("compile-all")
    ca.add_argument("folder", nargs="?", default="specs")
    ca.add_argument("-o", "--out", default="compiled")
    ca.add_argument("--no-lint", action="store_true")
    ch = sub.add_parser("check")
    ch.add_argument("spec")
    b = sub.add_parser("bundle")
    b.add_argument("specs", nargs="+")
    b.add_argument("-o", "--out", required=True)
    b.add_argument("--no-lint", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            s = S.load(a.spec)
            print("OK %s: %d fields, %d concerns" % (s["name"], len(s["fields"]), len(s["adversarial"])))
            for w in s["warnings"]:
                print("  warning:", w)
            return 0
        if a.cmd in ("compile", "compile-all"):
            paths = [a.spec] if a.cmd == "compile" else sorted(glob.glob(os.path.join(a.folder, "*.yaml")))
            rc = 0
            for p in paths:
                r = compiler.compile_spec(p, a.out, run_lint=not a.no_lint)
                o = r["risk"]
                print("compiled %-16s -> %s  cases=%d  lint=%s  equivalent %d/%d accepted, non-equivalent %d/%d accepted "
                      "(code alone: %d/%d)" % (
                          r["intent"], r["dir"], r["cases"], {True: "PASS", False: "FAIL", None: "n/a"}[r["lint"]],
                          o["eqsynth_truth_judge"]["equivalent_accepted"]["k"], o["eqsynth_truth_judge"]["equivalent_accepted"]["n"],
                          o["eqsynth_truth_judge"]["nonequivalent_accepted"]["k"], o["eqsynth_truth_judge"]["nonequivalent_accepted"]["n"],
                          o["eqsynth_yes_judge"]["nonequivalent_accepted"]["k"], o["eqsynth_yes_judge"]["nonequivalent_accepted"]["n"]))
                for w in r["warnings"]:
                    print("  warning:", w)
                if r["lint"] is False:
                    rc = 1
            return rc
        if a.cmd == "bundle":
            r = compiler.bundle(a.specs, a.out, run_lint=not a.no_lint)
            print(json.dumps({"path": r["path"], "intents": r["intents"],
                              "lint": (r["lint"] or {}).get("ok")}))
            return 0 if (r["lint"] is None or r["lint"]["ok"]) else 1
    except S.SpecError as e:
        print("eqsynth: refused:", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
