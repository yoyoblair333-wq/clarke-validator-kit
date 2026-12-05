#!/usr/bin/env python3
"""Re-check every claim this folder makes.

    bash setup_env.sh          # once: genlayer-test 0.29.2 venv + GenVM v0.2.16 runner
    python3 -I verify.py       # from this folder, in any shell

The script needs only the standard library. The test runs need a Python with genlayer-test 0.29.2
and the GenVM v0.2.16 release in ~/.cache/gltest-direct/ (setup_env.sh makes both). That Python is
TE_PY if set, else ~/.cache/translation-escrow/venv/bin/python if it exists, else this Python. When
the toolchain is missing, the checks that need it are reported as SKIP with the reason; they never
pass without running. genvm-lint is used when it is on PATH, else its check is a SKIP. Git history
checks are a SKIP outside a git checkout (for example in a `git archive` copy). The pinned studionet
files are checked over the network only with TE_NETWORK=1.

Exit status: 1 if any check fails, else 0.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PY = os.path.join(os.path.expanduser("~"), ".cache", "translation-escrow", "venv", "bin", "python")
PY = os.environ.get("TE_PY") or (DEFAULT_PY if os.path.exists(DEFAULT_PY) else sys.executable)
GLTEST_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "gltest-direct")
RUNNER = "1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"

PREREG_SHA = "d01518dd46a63366546990b912788c3012ed34388abe727d3c9a8b46885c9d2f"
PREREG_COMMIT = "5ee05d5f"
CONTRACT_COMMIT = "f07bc471"
TX_CAP = 30
EXPECTED_TESTS = 94
H1 = {"F01": "S1 FRONT_MATTER_KEYS", "F02": "S2 CODE_BLOCKS", "F03": "S3 CODE_CONTENT", "F04": "S4 HEADINGS",
      "F05": "S5 TABLES", "F06": "S6 OUTLINE", "F07": "S7 INLINE_CODE", "F08": "S8 URLS", "F09": "S9 NUMBERS",
      "F10": "S10 TAGS"}
# Words this folder must not contain, stored as sha256 of the lowercase word or two-word phrase.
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
SKIP_DIRS = {"__pycache__", "artifacts", ".pytest_cache"}

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))


def skip(name, why):
    results.append((name, None, why))
    print(f"  [SKIP] {name}: {why}")


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", HERE, *args], capture_output=True, text=True)


def in_git():
    return git("rev-parse", "--git-dir").returncode == 0


def toolchain_problem():
    """None if the Direct Mode toolchain is usable, else a one-line reason."""
    try:
        p = subprocess.run([PY, "-c", "import gltest.direct.sdk_loader, pytest, genlayer_py"],
                           capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"cannot run {PY}: {e}"
    if p.returncode != 0:
        last = (p.stderr.strip().splitlines() or ["import failed"])[-1]
        return f"genlayer-test 0.29.2 does not import with {PY} ({last}); run setup_env.sh or set TE_PY"
    if not os.path.isfile(os.path.join(GLTEST_CACHE, "genvm-universal-v0.2.16.tar.xz")):
        return f"GenVM v0.2.16 (runner py-genlayer:{RUNNER[:8]}...) is not in {GLTEST_CACHE}; run setup_env.sh"
    return None


def walk_files():
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            yield os.path.join(root, f)


def main():
    print("TranslationEscrow verification\n")

    # 1. pre-registration
    check("PREREG.md sha256 is the recorded value", sha(os.path.join(HERE, "PREREG.md")) == PREREG_SHA)
    if in_git():
        log = git("log", "--format=%h", "--", "PREREG.md").stdout.split()
        check("PREREG.md committed once", len(log) == 1 and log[0].startswith(PREREG_COMMIT[:7]), f"commits {log}")
        anc = subprocess.run(["git", "-C", HERE, "merge-base", "--is-ancestor", PREREG_COMMIT, CONTRACT_COMMIT]).returncode == 0
        check("pre-registration pushed before the contract", anc, f"{PREREG_COMMIT} before {CONTRACT_COMMIT}")
        at_prereg = git("ls-tree", "-r", "--name-only", PREREG_COMMIT, ".").stdout.split()
        check("no contract, test or test document existed at the pre-registration",
              at_prereg == ["PREREG.md"], ", ".join(at_prereg))
    else:
        skip("git history checks (3)", "not a git checkout")

    # 2. manifest
    bad, n = [], 0
    with open(os.path.join(HERE, "MANIFEST.sha256"), encoding="utf-8") as fh:
        for line in fh:
            h, p = line.rstrip("\n").split("  ", 1)
            n += 1
            full = os.path.join(HERE, p)
            if not os.path.exists(full) or sha(full) != h:
                bad.append(p)
    listed = {line.split("  ", 1)[1].rstrip("\n") for line in open(os.path.join(HERE, "MANIFEST.sha256"), encoding="utf-8")}
    unlisted = sorted(os.path.relpath(p, HERE) for p in walk_files()
                      if os.path.relpath(p, HERE) not in listed and os.path.basename(p) != "MANIFEST.sha256"
                      and not os.path.basename(p).startswith(".verify_"))
    check("MANIFEST.sha256 matches every listed file", not bad, f"{n} files" + (f", bad: {bad}" if bad else ""))
    check("every file in the folder is in MANIFEST.sha256", not unlisted, ", ".join(unlisted[:5]))

    # 3. test documents are exactly what the generator writes (NC4 is in the tests too)
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "make_cases.py"), "--check"],
                       capture_output=True, text=True)
    check("data/ case files equal scripts/make_cases.py output", p.returncode == 0, p.stdout.strip())

    # 4. the tests (H1, NC1 stage one, NC2, NC3, NC4, stage-two plumbing, lifecycle, sampling)
    print(f"  (test runs use {PY})")
    problem = toolchain_problem()
    if problem:
        for name in ("Direct Mode test suite", "H1: 10 of 10 faults rejected with their reason, 0 model calls",
                     "NC1 (stage one), NC2, NC3 pass stage one", "results/local/stage_one.json matches this run"):
            skip(name, problem)
    else:
        work = tempfile.mkdtemp(prefix="te-verify-")
        out = os.path.join(work, "results.jsonl")
        try:
            p = subprocess.run([PY, "-m", "pytest", "-c", os.path.join(HERE, "pytest.ini"), "--rootdir", HERE,
                                os.path.join(HERE, "tests")], cwd=work, capture_output=True, text=True,
                               env=dict(os.environ, TE_RESULTS=out))
            summary = next((ln for ln in reversed((p.stdout + p.stderr).splitlines()) if " passed" in ln or " failed" in ln), "")
            check("Direct Mode test suite", p.returncode == 0 and f"{EXPECTED_TESTS} passed" in summary and "failed" not in summary,
                  " ".join(summary.split()))
            rows = {}
            if os.path.exists(out):
                for ln in open(out, encoding="utf-8"):
                    r = json.loads(ln)
                    rows[r["case"]] = r
            h1 = [c for c, want in H1.items() if not (c in rows and rows[c]["status"] == "REJECTED"
                  and rows[c]["reason"].startswith(want + ":") and rows[c]["model_calls"] == 0)]
            check("H1: 10 of 10 faults rejected with their reason, 0 model calls", not h1 and len(rows) >= 10,
                  f"{10 - len(h1)}/10" + (f", wrong: {h1}" if h1 else ""))
            ctl = [c for c in ("NC1-stage-one", "NC2", "NC3-es", "NC3-ja") if rows.get(c, {}).get("status") != "SUBMITTED"]
            check("NC1 (stage one), NC2, NC3 pass stage one", not ctl, f"failing: {ctl}" if ctl else "4/4")
            saved = json.load(open(os.path.join(HERE, "results", "local", "stage_one.json"), encoding="utf-8"))
            same = sorted(saved["cases"], key=lambda r: r["case"]) == sorted(rows.values(), key=lambda r: r["case"])
            check("results/local/stage_one.json matches this run", same)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    # 5. genvm-lint
    lint = shutil.which("genvm-lint")
    if not lint:
        skip("genvm-lint check", "genvm-lint is not on PATH")
    else:
        p = subprocess.run([lint, "check", os.path.join(HERE, "contract", "translation_escrow.py")],
                           capture_output=True, text=True, timeout=600)
        txt = " ".join((p.stdout + p.stderr).split())
        check("genvm-lint check (lint + SDK validation)", p.returncode == 0 and "Lint passed" in txt and "Validation passed" in txt,
              txt[:120])

    # 6. studionet arm
    run_path = os.path.join(HERE, "results", "studionet", "run.json")
    if not os.path.exists(run_path):
        skip("studionet arm (H2)", "prepared, not run: results/studionet/run.json does not exist")
    else:
        run = json.load(open(run_path, encoding="utf-8"))
        txs = [s for s in run["steps"] if s.get("kind") == "transaction"]
        check(f"studionet transactions within the cap of {TX_CAP}", len(txs) <= TX_CAP, f"{len(txs)} counted, failed steps included")
        h2_path = os.path.join(HERE, "results", "studionet", "h2.json")
        if os.path.exists(h2_path):
            h2 = json.load(open(h2_path, encoding="utf-8"))
            check("results/studionet/h2.json is judged from run.json", h2.get("run_sha256") == sha(run_path))
            work = tempfile.mkdtemp(prefix="te-h2-")
            try:
                tmp = os.path.join(work, "h2.json")
                subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "judge_h2.py")],
                               capture_output=True, text=True, env=dict(os.environ, TE_H2_OUT=tmp))
                again = json.load(open(tmp, encoding="utf-8")) if os.path.exists(tmp) else None
            finally:
                shutil.rmtree(work, ignore_errors=True)
            check("H2 re-judged from the saved run equals results/studionet/h2.json", again == h2)
            check("H2: faithful es/ja PASS, M1-M5 planted passage not kept, NC1 FAIL, every evaluate MAJORITY_AGREE",
                  h2.get("h2_supported") is True,
                  ", ".join(f"{r['case']} {r['status']}" for r in h2.get("cases", [])))
            s1 = h2.get("structural_on_chain", {})
            check("F10 on chain: REJECTED with S10 TAGS", s1.get("status") == "REJECTED" and str(s1.get("reason", "")).startswith("S10 TAGS:"))
        else:
            skip("H2 judgment", "results/studionet/h2.json not written yet")
    if os.environ.get("TE_NETWORK") == "1":
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "run_studionet.py"), "--dry-run"],
                           capture_output=True, text=True, timeout=300)
        check("pinned studionet files readable and identical to data/", p.returncode == 0, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr.strip()[-200:])
    else:
        skip("pinned studionet files on raw.githubusercontent.com", "set TE_NETWORK=1")

    # 7. content hygiene
    hits = []
    for path in walk_files():
        try:
            t = open(path, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        words = re.findall(r"[a-z]+(?:-[a-z]+)?", t.lower())
        grams = words + [f"{a} {b}" for a, b in zip(words, words[1:])]
        if any(hashlib.sha256(g.encode()).hexdigest() in FORBIDDEN for g in grams):
            hits.append(os.path.relpath(path, HERE))
    check("no wording about who or what wrote this folder (every file, this one included)", not hits, ", ".join(hits[:5]))
    nodecfg = [os.path.relpath(p, HERE) for p in walk_files() if p.endswith((".json", ".jsonl"))
               and "node_config" in open(p, encoding="utf-8", errors="ignore").read()]
    check("no validator node_config block in saved records", not nodecfg, ", ".join(nodecfg))
    keys_path = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if os.path.exists(keys_path):
        secrets_ = [v for v in json.load(open(keys_path)).values() if isinstance(v, str) and len(v) >= 32]
        secrets_ += [v[2:] for v in secrets_ if v.startswith("0x")]
        n_hits = sum(1 for p in walk_files() for v in secrets_ if v in open(p, encoding="utf-8", errors="ignore").read())
        check("no private key from the local key file appears in the folder", n_hits == 0, f"{n_hits} matches")
    else:
        skip("private-key scan", f"no key file at {keys_path}")

    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if ok is False)
    skipped = sum(1 for _, ok, _ in results if ok is None)
    print(f"\n{passed}/{passed + failed} checks pass" + (f" ({skipped} skipped)" if skipped else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
