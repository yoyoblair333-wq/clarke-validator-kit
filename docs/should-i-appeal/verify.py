#!/usr/bin/env python3
"""Verify the "Should I appeal?" folder. Standard library only (+ `node` on PATH
to run the page's own JavaScript).

Checks
  V1  Python calculator passes all pre-registered vectors          (S1)
  V2  the page's JavaScript, run under node, passes all vectors     (S2)
  V3  JS and Python agree on 2,000 seeded random inputs per function (S2)
  V4  paper numbers: printed values and figure reads hold          (S1/S2)
  V5  property tests and negative controls pass (unittest)          (S3/S4)
  V6  the HTML is offline: no external loads                        (S5)
  V7  speed: each implementation answers all vectors in < 1 s       (S5)
  V8  GUIDE.md: every claim paragraph carries a citation; every
      theorem it names exists in the claims ledger on that page     (S6)
  V9  MANIFEST.sha256 matches                                       (S7)

Usage: python3 verify.py            (writes verify_results.json)
       python3 verify.py --no-write
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tests")]
import calc  # noqa: E402
import vectorcheck  # noqa: E402

LEDGER = os.path.join(HERE, "..", "..", "research", "claims-ledger", "ledger.json")
SEED = 20261205
RANDOM_PER_FN = 2000

HARNESS = r"""
const lines = require('fs').readFileSync(0, 'utf8').split('\n').filter(l => l.trim());
const out = [];
for (const l of lines) { const o = JSON.parse(l); out.push(JSON.stringify(SIA.run(o.fn, o.input))); }
process.stdout.write(out.join('\n') + '\n');
"""


def js_core():
    html = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    m = re.search(r"/\* CALC-CORE-BEGIN \*/(.*?)/\* CALC-CORE-END \*/", html, re.S)
    if not m:
        raise SystemExit("CALC-CORE markers not found in index.html")
    return m.group(1)


def make_js_runner():
    node = shutil.which("node")
    if not node:
        return None
    tmp = tempfile.mkdtemp(prefix="sia-")
    path = os.path.join(tmp, "harness.js")
    with open(path, "w") as fh:
        fh.write(js_core() + "\n" + HARNESS)

    def runner(calls):
        payload = "\n".join(json.dumps({"fn": f, "input": i}) for f, i in calls) + "\n"
        p = subprocess.run([node, path], input=payload, capture_output=True, text=True, timeout=60)
        if p.returncode != 0:
            raise RuntimeError(p.stderr)
        return [json.loads(x) for x in p.stdout.splitlines()]
    return runner


def py_runner(calls):
    return [calc.run(f, i) for f, i in calls]


# ---------------------------------------------------------------- V3
def random_inputs(r):
    """2,000 inputs per function, a mix of ordinary, extreme and invalid values."""
    def B():
        return 10 ** r.uniform(-3, 6)

    def terms():
        d = dict(B=B(), zeta=r.choice([0.5, 1.5, r.uniform(0, 4)]))
        for k, hi in (("m0", 100), ("lam", 1), ("f", 100), ("V", 500)):
            if r.random() < 0.6:
                d[k] = r.uniform(0, hi)
        if r.random() < 0.5:
            d["x"] = r.uniform(-200, 200)
        if r.random() < 0.02:
            d["B"] = r.choice([0, -1])
        return d

    gens = {
        "threshold": terms,
        "expected_value": lambda: dict(terms(), q=r.choice([r.random(), 0.0, 1.0, 1.0001])),
        "decide": lambda: dict(terms(), q=r.random(), K=r.uniform(0, 3000)),
        "calibrated_reward": lambda: dict(q_target=r.choice([r.uniform(0.001, 0.999), 0.0]), B=B(), m=r.uniform(0, 50)),
        "misspec_regret": lambda: dict(kappa=r.uniform(0.01, 10), t=r.random(), q_star=r.random()),
        "ladder": lambda: {},
        "afford_rung": lambda: dict(K=r.uniform(0, 5000), W=10 ** r.uniform(-2, 2), f=r.uniform(0, 100)),
        "entry": lambda: dict(N=r.randint(1, 200), v=r.uniform(0, 10), s=r.uniform(0, 10),
                              g=r.uniform(0, 25)),
        "allpay": lambda: dict(N=r.randint(1, 100), s=r.uniform(0, 100)),
        "availability": lambda: dict(B=B(), N=r.randint(0, 100), median=10 ** r.uniform(0, 4),
                                     sigma=r.uniform(0.05, 4)),
        "credibility": lambda: dict(a=r.uniform(-0.05, 1.05), c=r.uniform(-0.05, 1.05)),
        "credibility_counts": lambda: (lambda E: (lambda A: dict(E=E, A=A, C=r.randint(0, A + 1)))(r.randint(0, E)))(r.randint(0, 300)),
    }
    calls = []
    for fn, g in gens.items():
        for _ in range(RANDOM_PER_FN):
            calls.append((fn, g()))
    return calls


def same(a, b):
    if set(a) != set(b):
        return False
    for k in a:
        x, y = a[k], b[k]
        if isinstance(x, bool) or isinstance(x, str) or isinstance(x, list) or x is None:
            if x != y:
                return False
        else:
            if isinstance(y, bool) or not isinstance(y, (int, float)):
                return False
            if abs(x - y) > 1e-12 and abs(x - y) > 1e-12 * max(abs(x), abs(y)):
                return False
    return True


# ---------------------------------------------------------------- V6
def offline_check():
    html = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    bad = []
    for pat in (r"""(?:src|href)\s*=\s*["']?\s*(?:https?:)?//""", r"@import", r"url\(\s*['\"]?(?:https?:)?//",
                r"\bfetch\s*\(", r"XMLHttpRequest", r"\bimport\s*\(", r"WebSocket", r"navigator\.sendBeacon",
                r"<link[^>]+rel=[\"']?(?:stylesheet|preload|prefetch)"):
        if re.search(pat, html, re.I):
            bad.append(pat)
    urls = re.findall(r"https?://[^\s\"'<>)]+", html)
    return bad, urls


# ---------------------------------------------------------------- V8
THM = re.compile(r"\b(Theorem|Thm|Corollary|Cor|Proposition|Prop|Lemma|Definition|Remark|Mechanism Invariant)\.?\s+([A-G]\.\d+)"
                 r"(?:[^.\n]{0,60}?\bp\.\s?(\d+))?")
KIND = {"Theorem": "Theorem", "Thm": "Theorem", "Corollary": "Corollary", "Cor": "Corollary",
        "Proposition": "Proposition", "Prop": "Proposition", "Lemma": "Lemma",
        "Definition": "Definition", "Remark": "Remark", "Mechanism Invariant": "MechanismInvariant"}
CITE = re.compile(r"(\bp\.\s?\d+|@264e880|research/[a-z0-9-]+|Fig(?:ure)?\.? \d|eq\. \(\d\)|§[A-G0-9])")


def guide_check():
    text = open(os.path.join(HERE, "GUIDE.md"), encoding="utf-8").read()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text)]
    missing = []
    n_claims = 0
    for p in paras:
        if not p or p.startswith("#") or p.startswith("```") or p.startswith("|") or "<!-- no-claim -->" in p:
            continue
        for item in re.split(r"\n(?=\s*(?:[-*]|\d+\.)\s)", p):
            n_claims += 1
            if not CITE.search(item):
                missing.append(item[:90])
    ledger_bad, ledger_n = [], 0
    if os.path.exists(LEDGER):
        L = {c["id"]: c for c in json.load(open(LEDGER, encoding="utf-8"))["claims"]}
        for m in THM.finditer(text):
            kind, num, page = KIND[m.group(1)], m.group(2), m.group(3)
            cid = f"P4:{kind}:{num}"
            ledger_n += 1
            if cid not in L:
                ledger_bad.append(f"{cid} not in ledger")
            elif page and int(page) != L[cid]["anchor"]["page"]:
                # a statement may span pages; accept the next page too
                if int(page) not in (L[cid]["anchor"]["page"], L[cid]["anchor"]["page"] + 1):
                    ledger_bad.append(f"{cid} cited p.{page}, ledger p.{L[cid]['anchor']['page']}")
    return n_claims, missing, ledger_n, ledger_bad, os.path.exists(LEDGER)


# ---------------------------------------------------------------- V9
def manifest_check():
    path = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(path):
        return ["MANIFEST.sha256 missing"], 0
    bad, n = [], 0
    for line in open(path):
        line = line.strip()
        if not line:
            continue
        h, name = line.split(None, 1)
        name = name.lstrip("*")
        n += 1
        fp = os.path.join(HERE, name)
        if not os.path.exists(fp):
            bad.append(f"missing {name}")
        elif hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
            bad.append(f"hash differs {name}")
    return bad, n


def main():
    write = "--no-write" not in sys.argv
    R = {"version": calc.VERSION, "checks": {}}
    ok_all = True

    def record(name, ok, detail):
        nonlocal ok_all
        ok_all &= bool(ok)
        R["checks"][name] = {"pass": bool(ok), **detail}
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {json.dumps(detail)[:200]}")

    vecs = vectorcheck.load_vectors()
    t0 = time.perf_counter()
    py = vectorcheck.check_all(py_runner, vecs)
    t_py = time.perf_counter() - t0
    bad = [r for r in py if r[2]]
    record("V1_python_vectors", not bad, {"passed": len(py) - len(bad), "total": len(py), "failures": bad[:5]})

    js = make_js_runner()
    if js is None:
        record("V2_js_vectors", False, {"error": "node not found"})
    else:
        t0 = time.perf_counter()
        jr = vectorcheck.check_all(js, vecs)
        t_js = time.perf_counter() - t0
        jbad = [r for r in jr if r[2]]
        record("V2_js_vectors", not jbad, {"passed": len(jr) - len(jbad), "total": len(jr), "failures": jbad[:5]})

        calls = random_inputs(random.Random(SEED))
        a, b = py_runner(calls), js(calls)
        dis = [(c, x, y) for c, x, y in zip(calls, a, b) if not same(x, y)]
        n_err = sum(1 for x in a if "error" in x)
        record("V3_js_python_agreement", not dis,
               {"cases": len(calls), "functions": len({c[0] for c in calls}), "disagreements": len(dis),
                "error_cases_agreeing": n_err, "first": [str(d)[:160] for d in dis[:3]]})
        record("V7_speed", t_py < 1 and t_js < 1,
               {"python_s": round(t_py, 3), "js_including_node_start_s": round(t_js, 3)})

    paper = [r for r in py if r[1] in ("paper_exact", "paper_figure")]
    pbad = [r for r in paper if r[2]]
    record("V4_paper_numbers", not pbad,
           {"printed_exact": sum(1 for r in paper if r[1] == "paper_exact"),
            "figure_points": sum(1 for r in paper if r[1] == "paper_figure"), "failures": pbad})

    p = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", os.path.join(HERE, "tests"),
                        "-p", "test_*.py"], capture_output=True, text=True, cwd=HERE)
    tail = p.stderr.strip().splitlines()
    record("V5_properties_and_negative_controls", p.returncode == 0,
           {"summary": " ".join(t for t in tail[-3:] if t.strip())})

    badpat, urls = offline_check()
    record("V6_offline_html", not badpat and not urls, {"forbidden_patterns": badpat, "urls": urls})

    n_claims, missing, ln, lbad, has_ledger = guide_check()
    record("V8_guide_citations", not missing and not lbad and has_ledger,
           {"claim_paragraphs": n_claims, "uncited": missing, "theorem_mentions": ln,
            "ledger_mismatches": lbad, "ledger_found": has_ledger})

    mbad, mn = manifest_check()
    record("V9_manifest", not mbad, {"files": mn, "problems": mbad})

    R["all_pass"] = ok_all
    if write:
        with open(os.path.join(HERE, "verify_results.json"), "w") as fh:
            json.dump(R, fh, indent=1, sort_keys=True)
            fh.write("\n")
    print("ALL PASS" if ok_all else "SOME CHECKS FAILED")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
