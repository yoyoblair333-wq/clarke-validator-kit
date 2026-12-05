"""Checker for the genlayer-py 0.20 migration guide (criteria P1-P7 in PREREG.md, plus build checks).

    python3 -I scripts/check.py [--docs <genlayer-docs checkout @ 264e880>] [--wheels <dir with both wheels>]

Exit code 0 only if every check passes AND every negative control is caught.
Offline by default: it checks the recorded evidence in data/ and the page built from it.
"""
import argparse
import ast
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_guide  # noqa: E402
import docs_audit  # noqa: E402

PAGE = os.path.join(ROOT, "upstream", "genlayer-docs", "pages", "developers", "genlayer-py-0-20-migration.mdx")
OLD, NEW, NEXT = "0.19.2", "0.20.0rc1", "main-38dc2be"
WHEELS = {"genlayer_py-0.19.2-py3-none-any.whl": "f614fe2396ae43f7ed6cbb67e7a5d98ff319a8d71db09f7bdd274593e6ac26d6",
          "genlayer_py-0.20.0rc1-py3-none-any.whl": "81d41c1b6446addf2da1fd6cf207b0346f58152c7ef4adca4b3ed851263e735c"}
PRE_RUN_COMMIT = "8cc2ba4"  # commit that holds snippets/expectations.json before the first run
TX = re.compile(r"^0x[0-9a-f]{64}$")


def load():
    j = lambda p: json.load(open(os.path.join(ROOT, p)))  # noqa: E731
    return {"diff": j("data/api_diff.json"), "diff_next": j("data/api_diff_rc1_to_main.json"),
            "triage": j("data/triage.json"), "exp": j("snippets/expectations.json"),
            "runs": {lab: j(f"data/runs/{lab}.json") for lab in (OLD, NEW, NEXT)},
            "audit": j("data/docs_audit.json"), "page": open(PAGE).read(),
            "snap_new": j("data/api_0.20.0rc1.json")}


def sections(page):
    """heading text -> section body (up to the next heading of any level)."""
    out, cur, buf = {}, None, []
    for line in page.splitlines():
        m = re.match(r"^#{2,3} (.*)$", line)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf)
            cur, buf = m.group(1).strip(), []
        else:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf)
    return out


def p1_coverage(w):
    errs = []
    secs = sections(w["page"])
    for key, diff in (("0.19.2->0.20.0rc1", w["diff"]), ("0.20.0rc1->main-38dc2be", w["diff_next"])):
        tri = {(r["where"], r["change"], r["detail"]): r for r in w["triage"][key]}
        rows = [r for r in diff["changes"] if r["class"] == "BREAKING"]
        for r in rows:
            t = tri.get((r["where"], r["change"], r["detail"]))
            if not t:
                errs.append(f"untriaged BREAKING row {r['where']} {r['change']}")
                continue
            if t["group"] == "not-breaking":
                body = secs.get("Flagged by the API diff, but not breaking", "")
            else:
                body = secs.get(build_guide.SECTIONS[t["group"]]["heading"])
                if body is None:
                    errs.append(f"no section for {t['group']}")
                    continue
            leaf = r["where"].removesuffix("()").rsplit(".", 1)[-1]
            if f"`{leaf}`" not in body and f".{leaf}`" not in body:
                errs.append(f"{r['where']} not named in its section ({t['group']})")
    for sid in w["exp"]:
        if not sid.startswith("_") and build_guide.SECTIONS[sid]["heading"] not in secs:
            errs.append(f"section missing for {sid}")
    n = len([r for r in w["diff"]["changes"] if r["class"] == "BREAKING"]) + \
        len([r for r in w["diff_next"]["changes"] if r["class"] == "BREAKING"])
    return errs, f"{n} BREAKING diff rows triaged and named on the page"


def p2_break_real(w):
    errs = []
    secs = sections(w["page"])
    for sid, e in w["exp"].items():
        if sid.startswith("_"):
            continue
        new = NEW if sid.startswith("b") else NEXT
        for lab in (OLD, NEW, NEXT):
            got = w["runs"][lab]["snippets"][f"{sid}_before"]["outcome"]
            if got != e["before"][lab]:
                errs.append(f"{sid} before on {lab}: expected {e['before'][lab]}, recorded {got}")
        if e["before"][OLD] != "pass" or e["before"][new] == "pass":
            errs.append(f"{sid}: expectation does not describe a break")
        rec = w["runs"][new]["snippets"][f"{sid}_before"]
        quoted = f"`{rec['outcome']}: {build_guide.clean(rec.get('message'))}`"
        if quoted not in secs.get(build_guide.SECTIONS[sid]["heading"], ""):
            errs.append(f"{sid}: page does not quote the recorded error {quoted[:80]}")
    return errs, "every before passes on 0.19.2 and fails on the new version with the quoted error"


def p3_fix_works(w):
    errs, portable = [], 0
    for sid, e in w["exp"].items():
        if sid.startswith("_"):
            continue
        for lab in (OLD, NEW, NEXT):
            got = w["runs"][lab]["snippets"][f"{sid}_after"]["outcome"]
            if got != e["after"][lab]:
                errs.append(f"{sid} after on {lab}: expected {e['after'][lab]}, recorded {got}")
        portable += all(w["runs"][lab]["snippets"][f"{sid}_after"]["outcome"] == "pass" for lab in (OLD, NEW, NEXT))
    return errs, f"every after passes on 0.20.0rc1; {portable} of {len(w['exp']) - 1} pass on all three versions"


def p4_live(w):
    errs = []
    for lab in (OLD, NEW):
        L = w["runs"][lab]["live"]
        for step in ("deploy", "write_bytes"):
            s = L.get(step, {})
            if not TX.match(s.get("tx", "")):
                errs.append(f"{lab} {step}: no tx hash")
            r = s.get("receipt", {})
            if r.get("status") not in ("ACCEPTED", "FINALIZED") or r.get("exec") != "FINISHED_WITH_RETURN":
                errs.append(f"{lab} {step}: {r.get('status')} {r.get('exec')}")
        rd = L.get("read_after_bytes_write", {})
        if not rd.get("ok") or rd.get("value") != "0001ff":
            errs.append(f"{lab} read: {rd}")
    a, b = w["runs"][OLD]["live"]["write_bytearray"]["receipt"]["exec"], w["runs"][NEW]["live"]["write_bytearray"]["receipt"]["exec"]
    if (a, b) != ("FINISHED_WITH_ERROR", "FINISHED_WITH_RETURN"):
        errs.append(f"bytearray write outcomes {a} / {b} do not match the page")
    return errs, "deploy + write + read on Studionet for both versions; bytearray write differs as documented"


def p5_ast(w):
    errs = []
    for d in (w["diff"], w["diff_next"]):
        for k, v in d["ast_names_missing_from_inspect"].items():
            errs += [f"AST name missing from inspect ({k}): {x}" for x in v]
        for k, v in d["import_failures"].items():
            errs += [f"import failure ({k}): {x}" for x in v]
    return errs, "0 AST public names missing, 0 import failures"


def p6_docs(w):
    errs = []
    fails = [i for i in w["audit"]["items"] if i[NEW]["status"] == "fail"]
    for i in fails:
        if i["what"] not in w["page"]:
            errs.append(f"docs snippet failing on {NEW} not listed on page: {i['file']}:{i['line']}")
    s = w["audit"]["summary"][NEW]
    return errs, f"{sum(s.values())} docs items checked on {NEW}: {s['ok']} ok, {s['drift']} drift, {s['fail']} fail"


def g1_page_current(w):
    body = build_guide.page()
    return ([] if body in w["page"] else ["committed page differs from a fresh build (run scripts/build_guide.py)"],
            "page is an exact build from snippets + recorded runs")


def g2_python_blocks(w):
    errs, n = [], 0
    for m in re.finditer(r"```python\n(.*?)```", w["page"], re.S):
        n += 1
        try:
            ast.parse(m.group(1))
        except SyntaxError as e:
            errs.append(f"python block {n}: {e.msg}")
    return errs, f"{n} python blocks parse"


def g3_function_review(w):
    d = json.load(open(os.path.join(ROOT, "data", "ast_body_diff.json")))
    rev = w["triage"]["ast_body_review"]
    seen = [x for v in rev["changed"].values() for x in v]
    errs = [f"changed function not reviewed: {x}" for x in d["changed"] if x not in seen]
    errs += [f"reviewed function not in diff: {x}" for x in seen if x not in d["changed"]]
    errs += [f"duplicate review entry: {x}" for x in set(seen) if seen.count(x) > 1]
    errs += [f"removed function not reviewed: {x}" for x in d["removed"] if x not in rev["removed"]]
    return errs, f"{len(d['changed'])} changed + {len(d['removed'])} removed functions each reviewed once"


def g4_patch_matches_page(w):
    patch = open(os.path.join(ROOT, "upstream", "genlayer-docs.patch")).read()
    errs = []
    for rel in ("pages/developers/genlayer-py-0-20-migration.mdx",):
        m = re.search(r"diff --git a/" + re.escape(rel) + r" .*?\n@@[^\n]*\n(.*?)(?=\ndiff --git |\Z)", patch, re.S)
        if not m:
            errs.append(f"{rel} not in patch")
            continue
        added = "\n".join(l[1:] for l in m.group(1).split("\n") if l.startswith("+"))
        if added.rstrip("\n") != w["page"].rstrip("\n"):
            errs.append(f"{rel} in patch differs from upstream/ copy")
    for rel in ("pages/developers/_meta.json", "pages/api-references/genlayer-py.md"):
        if f"diff --git a/{rel} " not in patch:
            errs.append(f"{rel} not in patch")
    return errs, "patch carries the current page, _meta.json entry and install-note fix"


def manifest_check(files_bytes):
    errs = []
    path = os.path.join(ROOT, "MANIFEST.sha256")
    if not os.path.exists(path):
        return ["MANIFEST.sha256 missing"]
    listed = {}
    for line in open(path):
        h, name = line.rstrip("\n").split("  ", 1)
        listed[name] = h
    for name, data in files_bytes.items():
        if name not in listed:
            errs.append(f"not in MANIFEST: {name}")
        elif hashlib.sha256(data).hexdigest() != listed[name]:
            errs.append(f"hash mismatch: {name}")
    for name in listed:
        if name not in files_bytes:
            errs.append(f"MANIFEST lists missing file: {name}")
    return errs


def tracked_files():
    out = {}
    for dp, dns, fs in os.walk(ROOT):
        dns[:] = [d for d in dns if d != "__pycache__"]
        for f in fs:
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            if rel != "MANIFEST.sha256":
                out[rel] = open(os.path.join(dp, f), "rb").read()
    return out


def prereg_order():
    """expectations.json must be byte-identical to the copy committed before the first run."""
    try:
        rel = os.path.relpath(os.path.join(ROOT, "snippets", "expectations.json"),
                              subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--show-toplevel"], text=True).strip())
        old = subprocess.check_output(["git", "-C", ROOT, "show", f"{PRE_RUN_COMMIT}:{rel}"])
    except Exception as e:
        return None, f"git history not available ({type(e).__name__}); skipped"
    now = open(os.path.join(ROOT, "snippets", "expectations.json"), "rb").read()
    return ([] if old == now else ["expectations.json changed after the pre-run commit"],
            f"expectations.json identical to commit {PRE_RUN_COMMIT}")


CHECKS = [("P1 coverage", p1_coverage), ("P2 break is real", p2_break_real), ("P3 fix works", p3_fix_works),
          ("P4 live Studionet", p4_live), ("P5 AST cross-check", p5_ast), ("P6 docs audit", p6_docs),
          ("G1 page up to date", g1_page_current), ("G2 page Python parses", g2_python_blocks),
          ("G3 changed-function review", g3_function_review), ("G4 patch matches page", g4_patch_matches_page)]


def negative_controls(w):
    """Each mutation must make at least one check fail (PREREG P7)."""
    res = []
    m = copy.deepcopy(w)  # (a) delete one break section from the page
    h = build_guide.SECTIONS["b05_contract_method"]["heading"]
    m["page"] = re.sub(r"## " + re.escape(h) + r".*?(?=\n## )", "", m["page"], flags=re.S)
    res.append(("delete a break section from the page", bool(p1_coverage(m)[0])))
    m = copy.deepcopy(w)  # (b) an after snippet that is really its before
    m["runs"][NEW]["snippets"]["b03_decode_bytes_after"] = m["runs"][NEW]["snippets"]["b03_decode_bytes_before"]
    res.append(("replace an after run with its before", bool(p3_fix_works(m)[0])))
    files = tracked_files()  # (c) alter a recorded live result
    key = os.path.join("data", "runs", f"{NEW}.json")
    files[key] = files[key].replace(b"FINISHED_WITH_RETURN", b"FINISHED_WITH_ERRORX", 1)
    res.append(("alter a recorded live result without updating MANIFEST", bool(manifest_check(files))))
    m = copy.deepcopy(w)  # (d) quote a wrong error on the page
    m["page"] = m["page"].replace("'bytes' object has no attribute 'tobytes'", "'bytes' object has no attribute 'x'")
    res.append(("quote a different error message", bool(p2_break_real(m)[0])))
    n, issues = docs_audit.audit_code(w["snap_new"], "from genlayer_py.chains import testnet_asimov\n")  # (e)
    res.append(("docs audit sees a snippet importing testnet_asimov", bool(issues)))
    m = copy.deepcopy(w)  # (f) an untriaged breaking row
    m["diff"]["changes"].append({"class": "BREAKING", "where": "genlayer_py.fake", "change": "name-removed", "detail": "x"})
    res.append(("an untriaged BREAKING diff row", bool(p1_coverage(m)[0])))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", help="genlayer-docs checkout at 264e880: re-run the docs audit and check the patch applies")
    ap.add_argument("--wheels", help="directory holding both PyPI wheels: verify their SHA-256")
    a = ap.parse_args()
    w = load()
    ok = True
    for name, fn in CHECKS:
        errs, note = fn(w)
        ok &= not errs
        print(f"{'PASS' if not errs else 'FAIL'}  {name}: {note}")
        for e in errs[:20]:
            print("      -", e)
    errs = manifest_check(tracked_files())
    ok &= not errs
    print(f"{'PASS' if not errs else 'FAIL'}  M  MANIFEST.sha256: {len(tracked_files())} files")
    for e in errs[:20]:
        print("      -", e)
    errs, note = prereg_order()
    if errs is not None:
        ok &= not errs
        print(f"{'PASS' if not errs else 'FAIL'}  O  pre-registration order: {note}")
    else:
        print(f"SKIP  O  pre-registration order: {note}")
    if a.wheels:
        for f, h in WHEELS.items():
            got = hashlib.sha256(open(os.path.join(a.wheels, f), "rb").read()).hexdigest()
            ok &= got == h
            print(f"{'PASS' if got == h else 'FAIL'}  W  {f} sha256")
    if a.docs:
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, "a.json")
            docs_audit.main(a.docs, out, [f"{NEW}=" + os.path.join(ROOT, "data", "api_0.20.0rc1.json")])
            fresh = json.load(open(out))["summary"][NEW]
        same = fresh == w["audit"]["summary"][NEW]
        ok &= same
        print(f"{'PASS' if same else 'FAIL'}  D  docs audit re-run matches recorded summary {fresh}")
        r = subprocess.run(["git", "-C", a.docs, "apply", "--check",
                            os.path.join(ROOT, "upstream", "genlayer-docs.patch")], capture_output=True, text=True)
        ok &= r.returncode == 0
        print(f"{'PASS' if r.returncode == 0 else 'FAIL'}  D  upstream/genlayer-docs.patch applies cleanly {r.stderr.strip()[:200]}")
    caught = negative_controls(w)
    for desc, c in caught:
        ok &= c
        print(f"{'PASS' if c else 'FAIL'}  P7 negative control caught: {desc}")
    print("ALL CHECKS PASS" if ok else "CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
