"""Independent re-check of every number in README.md from the committed data. Standard library only.

python3 -I verify.py      -> prints PASS/FAIL per check, exit code 1 on any failure
"""
import difflib
import hashlib
import importlib.util
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import analyze  # noqa: E402
import render  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))


def load(rel):
    return json.load(open(os.path.join(ROOT, rel)))


def main():
    # V1 manifest
    man = {}
    for line in open(os.path.join(ROOT, "MANIFEST.sha256")):
        h, p = line.rstrip("\n").split("  ", 1)
        man[p] = h
    bad = [p for p, h in man.items() if hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() != h]
    on_disk = set()
    for dp, _, fs in os.walk(ROOT):
        if "__pycache__" in dp:
            continue
        for f in fs:
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            if rel != "MANIFEST.sha256":
                on_disk.add(rel)
    check("V1 MANIFEST.sha256 matches every file, and lists every file", not bad and on_disk == set(man),
          f"{len(man)} files; mismatched {bad[:3]}; unlisted {sorted(on_disk - set(man))[:3]}")

    # V2 corpus regenerates byte for byte
    spec = importlib.util.spec_from_file_location("bc", os.path.join(ROOT, "corpus", "build_corpus.py"))
    bc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bc)
    cases = load("corpus/cases.json")["cases"]
    diff = []
    for c in bc.CASES:
        src = c["_src"]
        if isinstance(src, str) and not src.startswith("@"):
            if open(os.path.join(ROOT, "corpus", "contracts", c["id"] + ".py")).read() != src:
                diff.append(c["id"])
    check("V2 corpus/contracts regenerate byte for byte from build_corpus.py", not diff and len(bc.CASES) == len(cases),
          f"{len(bc.CASES)} cases, differing {diff[:3]}")

    # V3 lint verdicts are for exactly these files
    lint = load("data/lint_verdicts.json")
    lintp = load("data/lint_verdicts_patched.json")
    mism = [c["id"] for c in cases for L in (lint, lintp) if L["cases"][c["id"]]["file_sha256"] !=
            hashlib.sha256(open(os.path.join(ROOT, "corpus", c["file"]), "rb").read()).hexdigest()]
    check("V3 linter verdicts (pinned and patched) were produced on the committed files", not mism,
          f"pinned linter = {lint['linter']}; mismatches {mism[:3]}")

    # V4 classification and matrices recompute
    outcomes, rules, summary = analyze.compute()
    o_s = load("data/outcomes.json")
    m_s = load("data/matrix.json")
    same = outcomes == o_s and rules == m_s["rules"] and \
        {k: v for k, v in summary.items()} == {k: v for k, v in m_s["summary"].items() if k != "sensitivity_S1"}
    check("V4 outcomes.json and matrix.json recompute from data/runtime and data/lint_verdicts.json", same)
    op, rp, sp = analyze.compute(lint_name="lint_verdicts_patched.json")
    mp = load("data/matrix_patched.json")
    check("V5 matrix_patched.json recomputes", rp == mp["rules"] and sp == mp["summary"])

    # V6 every scored case carries transaction evidence
    hexre = re.compile(r"^0x[0-9a-f]{64}$")
    missing = []
    for c in cases:
        rt = load("data/runtime/" + ("W001-requests" if c["id"] == "E103-import-missing" else c["id"]) + ".json")
        hs = [rt["deploy"].get("hash")] + [t.get("hash") for t in rt["calls"]]
        want_calls = len(c["calls"]) if analyze.tx_ok(rt["deploy"]) else 0  # no calls to a refused deploy
        if not all(h and hexre.match(h) for h in hs) or len(rt["calls"]) != want_calls:
            missing.append(c["id"])
    check("V6 every case has a deploy tx hash, and one tx hash per pre-registered call when the deploy succeeded", not missing, f"{missing[:3]}")

    # V7 minimal reproducers: every FP/FN differs from the clean template in few lines
    clean = open(os.path.join(ROOT, "corpus", "contracts", "CTL-clean.py")).read().splitlines()
    worst = 0
    worst_id = None
    for r, x in rules.items():
        for i in x["fp"] + x["fn"]:
            if i == "CTL-boilerplate":
                continue
            other = open(os.path.join(ROOT, "corpus", next(c["file"] for c in cases if c["id"] == i))).read().splitlines()
            n = sum(1 for d in difflib.unified_diff(clean, other, lineterm="", n=0)
                    if d[:1] in "+-" and not d.startswith(("+++", "---")))
            if n > worst:
                worst, worst_id = n, i
    check("V7 every false positive/negative is the clean template plus at most 8 changed lines", worst <= 8,
          f"largest: {worst_id} with {worst} changed lines")

    # V8 negative controls
    ctl = (outcomes["CTL-clean"]["class"] == "RUNS_OK" and not outcomes["CTL-clean"]["codes"]
           and outcomes["CTL-boilerplate"]["class"] == "RUNS_OK" and not outcomes["CTL-boilerplate"]["blocking"]
           and outcomes["CTL-syntax"]["class"] == "DEPLOY_REFUSED"
           and {"E001", "E102"} <= set(outcomes["CTL-syntax"]["codes"]))
    check("V8 negative controls: clean and boilerplate run with no blocking finding; syntax error gives "
          "E001+E102 and is refused", ctl)

    # V9 README generated block is current
    readme = open(os.path.join(ROOT, "README.md")).read()
    m = re.search(r"<!-- GENERATED:START -->\n(.*?)<!-- GENERATED:END -->", readme, re.S)
    check("V9 README generated tables equal scripts/render.py output", bool(m) and m.group(1) == render.render())

    # V10 S2 agreement claim
    a, n = render.s2_agreement()
    check("V10 validate-layer schema verdict equals Studionet gen_getContractSchema for all S2 contracts",
          a == n == 20, f"{a}/{n}")

    # V11 headline numbers quoted in README prose
    ob = summary["overall_blocking"]
    want = [f"{ob['precision']:.2f}", f"{ob['recall']:.2f}",
            f"{sp['overall_blocking']['precision']:.2f}", f"{sp['overall_blocking']['recall']:.2f}"]
    head = readme.split("<!-- GENERATED:START -->")[0]
    check("V11 headline precision/recall in README prose match the data", all(w in head for w in want), str(want))

    # V12 the 35 rule codes
    check("V12 35 rule codes scored (31 testable + 4 not testable)",
          len(analyze.RULES) == 35 and len(analyze.NOT_TESTABLE) == 4)

    print(f"\n{sum(RESULTS)}/{len(RESULTS)} checks pass")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
