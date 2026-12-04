"""Render README.md from atlas/readme_template.md: every number in the README comes from a data file.

    python -m atlas.report            -> README.md
    python -m atlas.report --check    -> exit 1 if README.md differs from a fresh render

Placeholders are {{ python expression }} evaluated against the data files (summary.json, discoveries.json,
claims.json, live runs, history, coverage, inputs, verify and leak reports, test count)."""
import csv
import gzip
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
TEMPLATE = os.path.join(HERE, "atlas", "readme_template.md")
OUT = os.path.join(HERE, "README.md")


def jl(name):
    p = os.path.join(DATA, name)
    return json.load(open(p)) if os.path.exists(p) else {}


def n(x):
    """Integer with thousands separators."""
    return f"{int(round(float(x))):,}"


def pct(x, d=1):
    return f"{100 * float(x):.{d}f}%"


def f(x, d=2):
    return f"{float(x):.{d}f}"


def ci(pair, d=2, as_pct=False):
    a, b = pair
    return f"{pct(a, d - 1)} to {pct(b, d - 1)}" if as_pct else f"{float(a):.{d}f} to {float(b):.{d}f}"


def sci(p):
    p = float(p)
    if p == 0:
        return "< 1e-300"
    e = int(math.floor(math.log10(p)))
    m = p / 10 ** e
    return f"{m:.1f}×10<sup>{e}</sup>" if e < -3 else f"{p:.3g}"


def short(h, k=10):
    return h[:k] + "…"


def tests_count():
    try:
        out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=HERE, capture_output=True,
                             text=True, timeout=600).stdout
        m = re.search(r"(\d+) tests? collected", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def context():
    S = jl("summary.json")
    D = jl("discoveries.json")
    claims = jl("claims.json")
    C = {c["id"]: c for c in claims.get("claims", [])}
    live = jl("live_run.json")
    LR = {}
    for st in live.get("steps", []):
        if st.get("method") == "certify":
            LR[st["run_id"]] = st
    attempts = [jl("live_run_attempt1.json"), jl("live_run_attempt2.json"), live]
    sent = [sum(1 for s in a.get("steps", []) if s.get("tx")) for a in attempts]
    H = {t["run_id"]: t for t in jl("history.json").get("transactions", [])}
    A2 = {st["run_id"]: st for st in jl("live_run_attempt2.json").get("steps", []) if st.get("method") == "certify"}
    with gzip.open(os.path.join(DATA, "atlas_tx.csv.gz"), "rt") as fh:
        tx = list(csv.DictReader(fh))
    kinds = Counter(t["kind"] for t in tx)
    cov = jl("field_coverage.json").get("overall", {})
    VR = jl("verify_report.json")
    LK = jl("leak_scan.json")
    fam = D.get("families", {})

    def surv(name, level, split):
        return next(r for r in fam[name][split]["results"] if r["level"] == level)

    def votes(run_id):
        v = Counter((LR[run_id].get("votes") or {}).values())
        return f"{v.get('agree', 0)}/{v.get('disagree', 0)}/{v.get('timeout', 0)}/{v.get('idle', 0)}"

    def yes(x):
        return "yes" if x else "no"

    def ret(run_id):
        return LR[run_id].get("returned") or {}

    return {"S": S, "D": D, "C": C, "LR": LR, "H": H, "kinds": kinds, "cov": cov, "VR": VR, "LK": LK, "fam": fam,
            "A2": A2, "sent": sent, "sent_total": sum(sent), "claims": claims, "tests": tests_count(), "surv": surv,
            "votes": votes, "ret": ret, "yes": yes, "n": n, "pct": pct, "f": f, "ci": ci, "sci": sci, "short": short,
            "len": len, "sum": sum, "sorted": sorted, "round": round, "max": max, "min": min}


def render():
    tpl = open(TEMPLATE).read()
    ctx = context()

    def sub(m):
        expr = m.group(1).strip()
        try:
            return str(eval(expr, dict(ctx, __builtins__={})))
        except Exception as e:
            raise SystemExit(f"README template: cannot evaluate {{{{{expr}}}}}: {e}")
    return re.sub(r"\{\{(.*?)\}\}", sub, tpl, flags=re.S)


def main(argv):
    txt = render()
    if "--check" in argv:
        same = os.path.exists(OUT) and open(OUT).read() == txt
        print("README.md is in sync with the data" if same else "README.md differs from a fresh render")
        return 0 if same else 1
    with open(OUT, "w") as fh:
        fh.write(txt)
    print(f"README.md rendered ({len(txt)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
