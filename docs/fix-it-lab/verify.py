#!/usr/bin/env python3
"""Re-check every claim the fix-it lab makes.

    bash setup_env.sh                                    once: toolchain + GenVM v0.2.16 runner
    FIL_PY=~/.cache/fix-it-lab/venv/bin/python python3 verify.py

The script itself needs only the standard library. The test runs need a Python with
genlayer-test 0.29.2 and the GenVM v0.2.16 release in ~/.cache/gltest-direct/ (setup_env.sh
makes both). The Python is FIL_PY if set, else ~/.cache/fix-it-lab/venv/bin/python if it exists,
else this Python. If that toolchain is missing, the checks that run tests are reported as SKIP
with the reason; they never pass without running. Citation checks against the upstream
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
DEFAULT_VENV_PY = os.path.join(os.path.expanduser("~"), ".cache", "fix-it-lab", "venv", "bin", "python")
PY = os.environ.get("FIL_PY") or (DEFAULT_VENV_PY if os.path.exists(DEFAULT_VENV_PY) else sys.executable)
GLTEST_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "gltest-direct")
RUNNER = "1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"
# Words the lab must not contain, stored as sha256 of the lowercase word or two-word phrase.
FORBIDDEN = {
    "32e83e92d45d71f69dcf9d214688f0375542108631b45d344e5df2eb91c11566",
    "a39a7ffad4a3013f29da97b84f264337f234c1cf9b3c40c7c30c677a8a18609a",
    "eea82f53ecaed277e542e8a867863be69c50efc4b94dad1f50a33944ca0c2f1f",
    "d4f0bc5a29de06b510f9aa428f1eedba926012b591fef7a518e776a7c9bd1824",
    "8c70b25cbbbe8e7935bbc70516181551934ae5e917b40d25c4a72bbbd865f2e4",
    "c857d09db23e6822e3600bc06ad8d58f92ed62bc8efd81c753f77048662cb97d",
    "c70eca6b0f88f44d81a41311647e50fda1ac454ec04ffd442b0eb4743a993131",
    "60965168ce762e949600281ba6d01fee136e5b6e8257b1f216f9025ed324474c",
    "7d3194f79e645c42e4396dda38be04766810ec6a00d00aced3ffc2a0a1f1a9ef",
    "8316b399af66208937f9fe28d70a160fa0d26060ab53df53cb5ab55c10eb4cfe",
    "7023691fe4775860fd1e99cb7cebe66fb8828d8c7552792d9111bb773a03fefa",
    "3ea125d0bff386e6754b3782b300016fc79a9cf8f8669c0a5c3db64467ddb681",
}


def toolchain_problem():
    """None if the Direct Mode toolchain is usable, else a one-line reason."""
    try:
        p = subprocess.run([PY, "-c", "import gltest.direct.sdk_loader, pytest, genlayer_py"],
                           capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"cannot run {PY}: {e}"
    if p.returncode != 0:
        last = (p.stderr.strip().splitlines() or ["import failed"])[-1]
        return f"genlayer-test 0.29.2 does not import with {PY} ({last}); run setup_env.sh and set FIL_PY"
    tarball = os.path.join(GLTEST_CACHE, "genvm-universal-v0.2.16.tar.xz")  # genlayer-test opens it on every run
    if not os.path.isfile(tarball):
        return f"GenVM v0.2.16 (runner py-genlayer:{RUNNER[:8]}...) is not in {GLTEST_CACHE}; run setup_env.sh"
    return None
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
    print(f"  (test runs use {PY})")
    problem = toolchain_problem()
    ws_on = None
    if problem:
        for name in ("NC1/P2: grader 0/12 on the untouched lab", "NC1/P2: grader 12/12 on the reference fixes",
                     "NC2/P1: every broken file fails for its own reason", "P3: plain Direct Mode misses faults 4, 7, 8, 9, 10, 11",
                     "P4: plain Direct Mode fails only fix 6", "data/grade_*.json match a fresh run (4 checks)",
                     "NC3/NC4 controls, rules on", "NC3/NC4 controls, rules off"):
            skip(name, problem)
    else:
        ws_on, sol_on = grade(False, "on"), grade(True, "on")
        ws_off, sol_off = grade(False, "off"), grade(True, "off")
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

    # 6. content hygiene: no wording about who or what wrote the lab (hashed list above)
    hits = []
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.startswith(".verify_") or f == "MANIFEST.sha256":
                continue
            p = os.path.join(root, f)
            try:
                t = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                continue
            words = re.findall(r"[a-z]+(?:-[a-z]+)?", t.lower())
            grams = words + [f"{a} {b}" for a, b in zip(words, words[1:])]
            if any(hashlib.sha256(g.encode()).hexdigest() in FORBIDDEN for g in grams):
                hits.append(os.path.relpath(p, HERE))
    check("no wording about who or what wrote the lab (every file, this one included)", not hits, ", ".join(hits[:5]))
    nodecfg = [os.path.join(r, f) for r, _, fs in os.walk(HERE) for f in fs if f.endswith((".json", ".jsonl"))
               and "node_config" in open(os.path.join(r, f), errors="ignore").read()]
    check("no validator node_config block in saved records", not nodecfg, ", ".join(nodecfg))

    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if ok is False)
    skipped = sum(1 for _, ok, _ in results if ok is None)
    print(f"\n{passed}/{passed + failed} checks pass" + (f" ({skipped} skipped)" if skipped else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
