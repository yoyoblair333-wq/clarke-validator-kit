#!/usr/bin/env python3
"""Keep every Intelligent Contract code block in genlayer-docs deployable.

Drop this file into genlayer-docs (for example as scripts/check_docs_contracts.py) and run it from
the repository root. Steps, per block:

  1. extract   every ```py / ```python block in pages/**/*.md(x) that contains `gl.Contract`
               (complete = a `Depends` header in its first three lines; otherwise a fragment)
  2. lint      `genvm-lint check --json` on the block (fragments: wrapped with a header and imports)
  3. direct    load + deploy the block in genlayer-test Direct Mode (constructor arguments from
               docs-contracts.json, default: none) and run any listed calls
  4. studionet (optional, --studionet) deploy complete blocks on studionet with genlayer-py

    python3 scripts/check_docs_contracts.py                       # extract + lint + direct
    python3 scripts/check_docs_contracts.py --only-changed origin/main
    python3 scripts/check_docs_contracts.py --studionet           # needs GENLAYER_PRIVATE_KEY

Exit status: 0 when every complete block passes and every fragment passes or is listed in
`allow_fragment_failures` in docs-contracts.json; 1 otherwise. A Markdown report is written to
$GITHUB_STEP_SUMMARY when set. Standard library only; genvm-lint, genlayer-test and genlayer-py are
used only if installed (a missing tool is reported as SKIPPED, never as a pass).

docs-contracts.json (optional, next to this script):
  {"blocks": {"pages/.../storage.mdx#1": {"ctor": ["Hello, World!"],
                                             "calls": [["get_storage", [], "Hello, World!"]],
                                             "mock_web": [["example\\.com", "<html>…</html>"]],
                                             "mock_llm": [[".*", "yes"]]}},
   "ignore_lint_codes": ["E105"],
   "allow_fragment_failures": {"pages/.../types/address.mdx#1": "why"}}
Keys are "<file>#<n>": the n-th contract block on that page (n from 1), so a key survives prose
edits; it changes only when a contract block is added or removed above it on the same page.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

# The GenVM release whose bundle contains the runner the docs pin (py-genlayer:1jb45aa8...). genvm-lint
# 0.11.0 validates against the newest bundle it has, which lacks that runner, and reports E101 for
# every block; when that happens (and GENVM_VERSION is not set) the check is retried once with this.
GENVM_VERSION = "v0.2.16"
OPEN = re.compile(r"^(\s*)(`{3,}|~{3,})\s*(\S*)(.*)$")
HEADER = '# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }\n'
WRAP = (HEADER + "\nfrom genlayer import *\nimport typing\nimport datetime\nimport collections.abc\n"
        "from dataclasses import dataclass\n\n")

DIRECT_RUNNER = r'''
import json, sys
from gltest.direct.vm import VMContext
from gltest.direct.loader import deploy_contract, create_address
spec = json.loads(sys.argv[2])
vm = VMContext()
out = {"deploy": None, "calls": []}
with vm.activate():
    vm.sender = create_address("ci")
    for pat, body in spec.get("mock_web", []):
        vm.mock_web(pat, {"status": 200, "body": body.encode("utf-8"), "method": "GET"})
    for pat, reply in spec.get("mock_llm", []):
        vm.mock_llm(pat, reply)
    try:
        c = deploy_contract(sys.argv[1], vm, *spec.get("ctor", []))
        out["deploy"] = "ok"
    except BaseException as e:
        out["deploy"] = "%s: %s" % (type(e).__name__, str(e)[:300])
    if out["deploy"] == "ok":
        for m, args, want in spec.get("calls", []):
            try:
                got = getattr(c, m)(*args)
                out["calls"].append([m, want is None or got == want, repr(got)[:120]])
            except BaseException as e:
                out["calls"].append([m, False, "%s: %s" % (type(e).__name__, str(e)[:200])])
print("@@CI@@" + json.dumps(out))
'''


def extract(root):
    out = []
    pages = os.path.join(root, "pages")
    files = []
    for dp, dn, fn in os.walk(pages):
        dn.sort()
        files += [os.path.join(dp, f) for f in fn if re.search(r"\.mdx?$", f)]
    for p in sorted(files, key=lambda x: os.path.relpath(x, root)):
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        lines = open(p, encoding="utf-8").read().split("\n")
        i = 0
        while i < len(lines):
            m = OPEN.match(lines[i])
            if not m:
                i += 1
                continue
            ind, fence, lang, _ = m.groups()
            close = re.compile(r"^\s*" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$")
            j = i + 1
            while j < len(lines) and not close.match(lines[j]):
                j += 1
            body = lines[i + 1:j]
            if lang.lower() in ("py", "python") and any("gl.Contract" in x for x in body):
                n = len(ind)
                body = [x[n:] if x[:n].strip() == "" else x for x in body]
                k = sum(1 for b in out if b["file"] == rel) + 1
                out.append({"key": f"{rel}#{k}", "file": rel, "line": i + 2,
                            "complete": any("Depends" in x for x in body[:3]),
                            "text": "\n".join(body).rstrip("\n") + "\n"})
            i = j + 1
    return out


def changed_files(base):
    p = subprocess.run(["git", "diff", "--name-only", base, "--", "pages"], capture_output=True, text=True)
    return set(p.stdout.split())


def _lint_json(exe, path, env):
    p = subprocess.run([exe, "check", "--json", path], capture_output=True, text=True, timeout=600, env=env)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1]), p
    except (ValueError, IndexError):
        return None, p


def lint(path, ignore=()):
    exe = shutil.which("genvm-lint")
    if not exe:
        return "SKIPPED", "genvm-lint not installed"
    j, p = _lint_json(exe, path, dict(os.environ))
    errs = [e.get("code") for e in ((j or {}).get("validate") or {}).get("errors", [])]
    if j is not None and "E101" in errs and "GENVM_VERSION" not in os.environ:
        # The default bundle lacks the runner the block pins: retry once against the docs' bundle.
        j2, p2 = _lint_json(exe, path, dict(os.environ, GENVM_VERSION=GENVM_VERSION))
        if j2 is not None and "E101" not in [e.get("code") for e in (j2.get("validate") or {}).get("errors", [])]:
            j, p = j2, p2
    if j is None:
        return "FAIL", (p.stderr or p.stdout)[-300:]
    if j.get("ok"):
        return "PASS", ""
    msgs = [(w.get("code"), f"{w.get('code')} line {w.get('line')}: {w.get('msg')}")
            for w in (j.get("lint") or {}).get("warnings", []) if str(w.get("code", "")).startswith("E")]
    msgs += [(e.get("code"), f"{e.get('code')}: {e.get('msg')}") for e in (j.get("validate") or {}).get("errors", [])]
    left = [m for c, m in msgs if c not in ignore]
    if not left:
        return "PASS", "ignored: " + ", ".join(sorted({c for c, _ in msgs}))
    return "FAIL", "; ".join(left)[:500]


def direct(path, spec, py):
    try:
        p = subprocess.run([py, "-c", DIRECT_RUNNER, path, json.dumps(spec)], capture_output=True, text=True,
                           timeout=300)
    except subprocess.TimeoutExpired:
        return "FAIL", "timeout"
    for line in p.stdout.splitlines():
        if line.startswith("@@CI@@"):
            r = json.loads(line[6:])
            if r["deploy"] != "ok":
                return "FAIL", r["deploy"]
            bad = [c for c in r["calls"] if not c[1]]
            return ("FAIL", "; ".join(f"{m}: {g}" for m, _, g in bad)) if bad else ("PASS", "")
    if "No module named 'gltest'" in p.stderr:
        return "SKIPPED", "genlayer-test not installed"
    return "FAIL", p.stderr[-300:]


def studionet(text, spec):
    try:
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet as chain
    except ImportError:
        return "SKIPPED", "genlayer-py not installed"
    key = os.environ.get("GENLAYER_PRIVATE_KEY")
    if not key:
        return "SKIPPED", "GENLAYER_PRIVATE_KEY not set"
    client = create_client(chain=chain, account=create_account(key))
    h = client.deploy_contract(code=text, args=spec.get("ctor", []))
    r = client.wait_for_transaction_receipt(transaction_hash=h, interval=30000, retries=40)
    ok = str(r.get("txExecutionResultName")) == "FINISHED_WITH_RETURN" and str(
        r.get("status_name") or r.get("status")) in ("ACCEPTED", "FINALIZED")
    return ("PASS" if ok else "FAIL"), f"tx {h if isinstance(h, str) else h.hex()}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs-contracts.json"))
    ap.add_argument("--only-changed", metavar="BASE")
    ap.add_argument("--studionet", action="store_true")
    ap.add_argument("--python", default=sys.executable, help="interpreter with genlayer-test installed")
    a = ap.parse_args()
    cfg = json.load(open(a.config)) if os.path.exists(a.config) else {}
    allow = set(cfg.get("allow_fragment_failures", []))
    blocks = extract(a.root)
    if a.only_changed:
        ch = changed_files(a.only_changed)
        blocks = [b for b in blocks if b["file"] in ch]
    rows, failed = [], 0
    with tempfile.TemporaryDirectory() as td:
        for n, b in enumerate(blocks):
            spec = (cfg.get("blocks") or {}).get(b["key"], {})
            text = b["text"] if b["complete"] else WRAP + b["text"]
            path = os.path.join(td, f"block{n:03d}.py")
            open(path, "w", encoding="utf-8").write(text)
            res = {"lint": lint(path, set(cfg.get("ignore_lint_codes", []))), "direct": direct(path, spec, a.python)}
            if a.studionet and b["complete"]:
                res["studionet"] = studionet(text, spec)
            bad = any(v[0] == "FAIL" for v in res.values())
            allowed = bad and not b["complete"] and b["key"] in allow
            if bad and not allowed:
                failed += 1
            rows.append((b, res, bad, allowed))
            print(f"{'FAIL' if bad and not allowed else 'ok  '} {b['key']} (line {b['line']}) "
                  + " ".join(f"{k}={v[0]}" for k, v in res.items())
                  + "".join(f"\n     {k}: {v[1]}" for k, v in res.items() if v[0] == "FAIL"), flush=True)
    comp = sum(1 for b, *_ in rows if b["complete"])
    summary = [f"### Docs contract blocks: {len(rows)} checked ({comp} complete, {len(rows) - comp} fragments), "
               f"{failed} failing", "", "| Block | Kind | Lint | Direct | Studionet | Note |", "|:--|:--|:--|:--|:--|:--|"]
    for b, res, bad, allowed in rows:
        note = "; ".join(v[1] for v in res.values() if v[0] == "FAIL")[:160] + (" (allowed)" if allowed else "")
        summary.append(f"| `{b['key']}` | {'complete' if b['complete'] else 'fragment'} | {res['lint'][0]} | "
                       f"{res['direct'][0]} | {res.get('studionet', ('-',))[0]} | {note} |")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("\n".join(summary) + "\n")
    print(summary[0])
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
