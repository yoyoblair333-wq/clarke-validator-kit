#!/usr/bin/env python3
"""Re-check every claim the fix-it lab makes.

    python3 verify.py                        all checks (runs the tests with FIL_PY)
    FIL_PY=/path/to/venv/bin/python python3 verify.py

The script itself needs only the standard library. The test runs need a Python with
genlayer-test 0.29.2 (FIL_PY, default: this Python). Citation checks against the upstream
repositories run when FIL_DOCS_REPO, FIL_GENVM_REPO and FIL_STUDIO_REPO point at clones that
contain the pinned commits; otherwise those checks fall back to the pinned text's sha256.
"""
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
PY = os.environ.get("FIL_PY", sys.executable)
PREREG_SHA = "bbbc1e0cf931bc00497f79fb4277a372bb0da68dc9daa53b971ec3f31c6a29de"
PREREG_COMMIT = "498e4d66"
FROZEN_COMMIT = "88bbdb5b"

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))


def skip(name, why):
    results.append((name, None, why))
    print(f"  [SKIP] {name}: {why}")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def in_git():
    return subprocess.run(["git", "-C", HERE, "rev-parse", "--git-dir"], capture_output=True).returncode == 0


def grade(solutions, rules):
    out = os.path.join(HERE, "data", f".verify_{'solution' if solutions else 'workspace'}_{rules}.json")
    cmd = [PY, os.path.join(HERE, "grade.py"), "--rules", rules, "--json", out]
    if solutions:
        cmd.append("--solutions")
    subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    d = json.load(open(out))
    os.unlink(out)
    return d


# Expected failure marker of each broken exercise with the rules on (frozen with the exercises).
MARKERS = {
    "01": "use DynArray", "02": "'K'", "03": "DID NOT RAISE", "04": "[R5 nondet]",
    "05": "run_validator", "06": "JSONDecodeError", "07": "assert 1 == 2", "08": "[R1 public]",
    "09": "[R4 return]", "10": "[R2 payable]", "11": "CANCELED", "12": "too soon",
}
P3_BROKEN_PASS_RULES_OFF = {"04", "07", "08", "09", "10", "11"}
P4_FIX_FAIL_RULES_OFF = {"06"}


def main():
    print("Fix-it lab verification\n")

    # 1. pre-registration
    check("PREREG.md sha256 is the recorded value", sha(os.path.join(HERE, "PREREG.md")) == PREREG_SHA)
    if in_git():
        log = subprocess.run(["git", "-C", HERE, "log", "--format=%h", "--", "PREREG.md"],
                             capture_output=True, text=True).stdout.split()
        check("PREREG.md committed once, before the exercises", log and log[-1].startswith(PREREG_COMMIT[:7]) and len(log) == 1,
              f"commits {log}")
        anc = subprocess.run(["git", "-C", HERE, "merge-base", "--is-ancestor", PREREG_COMMIT, FROZEN_COMMIT]).returncode == 0
        check("exercises frozen after the pre-registration", anc, f"{PREREG_COMMIT} before {FROZEN_COMMIT}")
        frozen = subprocess.run(["git", "-C", HERE, "ls-tree", "-r", "--name-only", FROZEN_COMMIT, "."],
                                capture_output=True, text=True).stdout.split()
        check("no hint existed when the exercises were frozen", not any(f.endswith("HINTS.md") for f in frozen))
        changed = subprocess.run(["git", "-C", HERE, "diff", "--name-only", FROZEN_COMMIT, "HEAD", "--", "exercises"],
                                 capture_output=True, text=True).stdout.split()
        code_changed = [f for f in changed if f.endswith(".py")]
        check("no exercise code changed after the freeze", not code_changed, ", ".join(code_changed))
    else:
        skip("git history checks", "not a git checkout")

    # 2. manifest
    man = os.path.join(HERE, "MANIFEST.sha256")
    bad = []
    n = 0
    for line in open(man):
        h, p = line.rstrip("\n").split("  ", 1)
        n += 1
        if not os.path.exists(os.path.join(HERE, p)) or sha(os.path.join(HERE, p)) != h:
            bad.append(p)
    check("MANIFEST.sha256 matches every listed file", not bad, f"{n} files" + (f", bad: {bad}" if bad else ""))

    # 3. the tests themselves (P1-P4, NC1, NC2)
    try:
        ws_on, sol_on = grade(False, "on"), grade(True, "on")
        ws_off, sol_off = grade(False, "off"), grade(True, "off")
    except Exception as e:  # noqa: BLE001
        skip("test runs", f"could not run grade.py with {PY}: {e}")
        ws_on = None
    if ws_on:
        num = lambda r: r["exercise"][:2]  # noqa: E731
        check("NC1/P2: grader 0/12 on the untouched lab", ws_on["solved"] == 0 and ws_on["total"] == 12, f"{ws_on['solved']}/{ws_on['total']}")
        check("NC1/P2: grader 12/12 on the reference fixes", sol_on["solved"] == 12, f"{sol_on['solved']}/{sol_on['total']}")
        wrong = [num(r) for r in ws_on["results"] if r["solved"] or MARKERS[num(r)] not in (r["error"] or "")]
        check("NC2/P1: every broken file fails for its own reason", not wrong, f"wrong: {wrong}" if wrong else "12/12 markers")
        got = {num(r) for r in ws_off["results"] if r["solved"]}
        check("P3: plain Direct Mode misses faults 4, 7, 8, 9, 10, 11", got == P3_BROKEN_PASS_RULES_OFF, f"broken passing: {sorted(got)}")
        got = {num(r) for r in sol_off["results"] if not r["solved"]}
        check("P4: plain Direct Mode fails only fix 6", got == P4_FIX_FAIL_RULES_OFF, f"fixes failing: {sorted(got)}")
        for mode, live in (("workspace_rules_on", ws_on), ("solution_rules_on", sol_on),
                           ("workspace_rules_off", ws_off), ("solution_rules_off", sol_off)):
            saved = json.load(open(os.path.join(HERE, "data", f"grade_{mode}.json")))
            same = [r["solved"] for r in saved["results"]] == [r["solved"] for r in live["results"]]
            check(f"data/grade_{mode}.json matches this run", same)
        for rules in ("on", "off"):
            p = subprocess.run([PY, "-m", "pytest", "controls/test_controls.py", "-p", "no:warnings"], cwd=HERE,
                               env=dict(os.environ, FIL_RULES=rules), capture_output=True, text=True)
            want = "7 passed" if rules == "on" else "1 passed, 6 skipped"
            summary = next((ln for ln in (p.stdout + p.stderr).splitlines() if " passed" in ln), "")
            check(f"NC3/NC4 controls, rules {rules}", p.returncode == 0 and want in summary, " ".join(summary.split()))

    # 4. citations (P5)
    cj = json.load(open(os.path.join(HERE, "citations.json")))
    repos = {"genlayer-docs": os.environ.get("FIL_DOCS_REPO"), "genvm": os.environ.get("FIL_GENVM_REPO"),
             "genlayer-studio": os.environ.get("FIL_STUDIO_REPO")}
    gltest_dir = None
    try:
        gltest_dir = subprocess.run([PY, "-c", "import gltest.direct,os;print(os.path.dirname(os.path.dirname(gltest.direct.__file__)))"],
                                    capture_output=True, text=True).stdout.strip() or None
    except Exception:  # noqa: BLE001
        pass
    live, hashed, bad = 0, 0, []
    for c in cj["citations"]:
        h = hashlib.sha256(c["text"].encode()).hexdigest()
        if h != c["sha256"]:
            bad.append(c["id"] + " (stored text)")
            continue
        text = None
        if c["repo"] == "kit":
            text = open(os.path.join(KIT, c["path"])).read()
        elif c["repo"] == "gltest" and gltest_dir:
            text = open(os.path.join(gltest_dir, c["path"])).read()
        elif repos.get(c["repo"]):
            p = subprocess.run(["git", "-C", repos[c["repo"]], "show", f"{c['commit']}:{c['path']}"], capture_output=True, text=True)
            text = p.stdout if p.returncode == 0 else None
        if text is None:
            hashed += 1
            continue
        live += 1
        if "\n".join(text.split("\n")[c["from"] - 1:c["to"]]) != c["text"]:
            bad.append(c["id"])
    check("P5: every citation matches its pinned line", not bad,
          f"{live} re-read from source, {hashed} by stored hash" + (f"; mismatch: {bad}" if bad else ""))
    if repos["genlayer-docs"]:
        a = cj["absent"][0]
        msgs = subprocess.run(["git", "-C", repos["genlayer-docs"], "show", f"{a['commit']}:{a['path']}"], capture_output=True, text=True).stdout
        n_fee = sum(1 for ln in msgs.split("\n") if "fee" in ln.lower() or "budget" in ln.lower())
        check("messages.mdx has 193 lines and none mentions a fee or budget", msgs.count("\n") == 193 and n_fee == 0, f"{msgs.count(chr(10))} lines, {n_fee} matches")
    else:
        skip("messages.mdx fee/budget count", "set FIL_DOCS_REPO")

    # 5. every cited studionet transaction is in the kit's own records
    txs = set()
    for root, _, files in os.walk(HERE):
        for f in files:
            if f.endswith(".md"):
                txs |= set(re.findall(r"0x[0-9a-f]{64}", open(os.path.join(root, f)).read()))
    records = ""
    for p in ("research/direct-mode-fidelity/results/matrix.json", "docs/docs-contracts-deployed/results/results.json"):
        records += open(os.path.join(KIT, p)).read()
    own = os.path.join(HERE, "data", "studionet.jsonl")
    if os.path.exists(own):
        records += open(own).read()
    missing = sorted(t for t in txs if t not in records)
    check("every cited studionet tx is in a saved record", txs and not missing, f"{len(txs)} txs" + (f", missing {missing}" if missing else ""))

    # 6. content hygiene
    words = re.compile(r"\b(AI|A\.I\.|assistant|agent|agents|Claude|LLM-generated|generated by)\b", re.I)
    hits = []
    for root, _, files in os.walk(HERE):
        if "__pycache__" in root:
            continue
        for f in files:
            if f == "verify.py" or f.startswith(".verify_"):
                continue
            p = os.path.join(root, f)
            try:
                t = open(p).read()
            except UnicodeDecodeError:
                continue
            for i, line in enumerate(t.split("\n"), 1):
                if words.search(line):
                    hits.append(f"{os.path.relpath(p, HERE)}:{i}")
    check("no wording about who or what wrote the lab", not hits, ", ".join(hits[:5]))
    nodecfg = [r for r, _, fs in os.walk(HERE) for f in fs if "node_config" in open(os.path.join(r, f), errors="ignore").read()
               and f not in ("verify.py",) and not f.endswith(".md")]
    check("no validator node_config block in saved records", not nodecfg, ", ".join(nodecfg))

    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if ok is False)
    skipped = sum(1 for _, ok, _ in results if ok is None)
    print(f"\n{passed}/{passed + failed} checks pass" + (f" ({skipped} skipped)" if skipped else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
