"""CI gate: fail when a package's type completeness drops below a floor (stdlib only).

    pyright --verifytypes genlayer_py --ignoreexternal --outputjson > vt.json || true
    python3 ci/verifytypes_gate.py vt.json --min 99.0

Exit 1 if py.typed is missing, if completeness < --min, or if any exported symbol has an unknown type
(--max-unknown, default 0).
"""
import argparse, json, sys
ap = argparse.ArgumentParser(); ap.add_argument("report"); ap.add_argument("--min", type=float, default=99.0); ap.add_argument("--max-unknown", type=int, default=0)
a = ap.parse_args()
t = json.load(open(a.report))["typeCompleteness"]
score = 100 * t["completenessScore"]; unknown = t["exportedSymbolCounts"]["withUnknownType"]
problems = []
if not t.get("pyTypedPath"): problems.append("no py.typed in the installed package: type checkers will treat it as untyped")
if score < a.min: problems.append(f"type completeness {score:.2f}% < floor {a.min:.2f}%")
if unknown > a.max_unknown: problems.append(f"{unknown} exported symbols have unknown types (max {a.max_unknown})")
print(f"{t.get('packageName')}: completeness {score:.2f}%, unknown {unknown}, py.typed {'yes' if t.get('pyTypedPath') else 'NO'}")
for p in problems: print("FAIL:", p)
sys.exit(1 if problems else 0)
