"""S1: run the 49 pre-registered control cases. Standard library only.

python3 -I scripts/run_controls.py [--out data/controls.json]
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from glsourcify.canon import gs_compare  # noqa: E402


def load(name):
    p = os.path.join(ROOT, "contracts", "demo_target.py") if name == "base.py" else os.path.join(ROOT, "cases", "files", name)
    with open(p, "rb") as f:
        return f.read()


def check(case, r):
    e = case["expect"]
    ok = r["source_match"] == e["source_match"]
    for want in e.get("reasons_include", []):
        ok = ok and any(got.startswith(want) for got in r["reasons"])
    for want in e.get("warnings_include", []):
        ok = ok and want in r["warnings"]
    return ok


def run():
    exp = json.load(open(os.path.join(ROOT, "cases", "expected.json")))
    rows = []
    for c in exp["cases"]:
        r = gs_compare(load(c["onchain"]), load(c["claimed"]))
        rows.append({"id": c["id"], "description": c["description"], "expect": c["expect"],
                     "got": {k: r[k] for k in ("source_match", "reasons", "warnings", "onchain_canon_sha256", "claimed_canon_sha256")},
                     "pass": check(c, r)})
    post = []
    ph = os.path.join(ROOT, "cases", "posthoc_expected.json")
    if os.path.exists(ph):
        for c in json.load(open(ph))["cases"]:
            r = gs_compare(load(c["onchain"]), load(c["claimed"]))
            post.append({"id": c["id"], "description": c["description"], "expect": c["expect"],
                         "got": {k: r[k] for k in ("source_match", "reasons", "warnings")}, "pass": check(c, r)})
    return {"python": "%d.%d.%d" % sys.version_info[:3], "cases": len(rows), "passed": sum(x["pass"] for x in rows), "rows": rows,
            "posthoc": post, "posthoc_passed": sum(x["pass"] for x in post)}


if __name__ == "__main__":
    res = run()
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    for x in res["rows"]:
        if not x["pass"]:
            print("FAIL", x["id"], x["description"], x["got"]["source_match"], x["got"]["reasons"], x["got"]["warnings"])
    print(f"S1 controls: {res['passed']} / {res['cases']} pre-registered, post-hoc {res['posthoc_passed']} / {len(res['posthoc'])}, on Python {res['python']}")
    if out:
        with open(os.path.join(ROOT, out), "w") as f:
            json.dump(res, f, indent=1, ensure_ascii=True)
            f.write("\n")
