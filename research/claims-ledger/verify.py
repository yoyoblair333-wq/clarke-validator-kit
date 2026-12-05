#!/usr/bin/env python3
"""Independent integrity check for the claims ledger. Standard library only.

    python3 verify.py [--papers DIR] [--no-git]

Checks (PREREGISTRATION.md test S4, S5):
  1. ledger.json validates against schema/ledger.schema.json (own validator).
  2. IDs are unique; ledger.csv carries exactly the same IDs.
  3. The pinned .txt files match the SHA-256 in the ledger header.
  4. Every anchor is real: the line exists, its page (1 + form feeds before it)
     equals the stated page, and the quote is a substring of that line.
     Numbers: the value appears inside the quote.
  5. Every depends_on / refers_to target exists; the depends_on graph is acyclic.
  6. Every check link resolves: the commit exists, the file exists at that
     commit, and the target ID appears in it as a whole token.
  7. check_status agrees with the checks; any status but 'unchecked' has a link.
  8. index.html embeds the same ledger and loads nothing from the network.
  9. PREREGISTRATION.sha256 and MANIFEST.sha256 match the files.
Exit code 0 only if every check passes. Writes verify_results.json.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEMS = {
    "WP": "genlayer-whitepaper-v2", "P1": "part-1-aggregate-disambiguation-systems",
    "P2": "part-2-adaptive-economic-disambiguation", "P3": "part-3-layered-formal-verification",
    "P4": "part-4-multi-agent-appeal-games",
}
results = {}


def record(name, ok, detail=""):
    results[name] = {"pass": bool(ok), "detail": detail}
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


# ------------------------------------------------------------ 1. schema
def validate(node, schema, path, errs):
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        okt = False
        for ty in types:
            if ty == "object" and isinstance(node, dict): okt = True
            elif ty == "array" and isinstance(node, list): okt = True
            elif ty == "string" and isinstance(node, str): okt = True
            elif ty == "integer" and isinstance(node, int) and not isinstance(node, bool): okt = True
            elif ty == "null" and node is None: okt = True
        if not okt:
            errs.append(f"{path}: expected {types}, got {type(node).__name__}")
            return
    if "enum" in schema and node not in schema["enum"]:
        errs.append(f"{path}: {node!r} not in enum")
    if isinstance(node, str):
        if "pattern" in schema and not re.search(schema["pattern"], node):
            errs.append(f"{path}: {node!r} does not match {schema['pattern']}")
        if "minLength" in schema and len(node) < schema["minLength"]:
            errs.append(f"{path}: shorter than {schema['minLength']}")
        if "maxLength" in schema and len(node) > schema["maxLength"]:
            errs.append(f"{path}: longer than {schema['maxLength']}")
    if isinstance(node, int) and "minimum" in schema and node < schema["minimum"]:
        errs.append(f"{path}: below minimum")
    if isinstance(node, dict):
        for r in schema.get("required", []):
            if r not in node:
                errs.append(f"{path}: missing {r}")
        props = schema.get("properties", {})
        for k, v in node.items():
            if k in props:
                validate(v, props[k], f"{path}.{k}", errs)
            elif isinstance(schema.get("additionalProperties"), dict):
                validate(v, schema["additionalProperties"], f"{path}.{k}", errs)
    if isinstance(node, list) and "items" in schema:
        for i, v in enumerate(node):
            validate(v, schema["items"], f"{path}[{i}]", errs)


def git(*args):
    # LEDGER_GIT_CWD lets a copy of this folder outside the repository resolve
    # links against a checkout of clarke-validator-kit (used by negative_controls.py).
    return subprocess.run(["git", *args], cwd=os.environ.get("LEDGER_GIT_CWD", HERE), capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default=os.path.join(HERE, "papers"))
    ap.add_argument("--no-git", action="store_true", help="skip link resolution (not a full pass)")
    args = ap.parse_args()
    ledger = json.load(open(os.path.join(HERE, "ledger.json"), encoding="utf-8"))
    schema = json.load(open(os.path.join(HERE, "schema", "ledger.schema.json"), encoding="utf-8"))
    claims = ledger["claims"]

    errs = []
    validate(ledger, schema, "$", errs)
    record("1_schema", not errs, f"{len(claims)} claims; {len(errs)} errors" + (f"; first: {errs[:3]}" if errs else ""))

    ids = [c["id"] for c in claims]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    with open(os.path.join(HERE, "ledger.csv"), newline="", encoding="utf-8") as f:
        csv_ids = [r["id"] for r in csv.DictReader(f)]
    record("2_ids", not dup and csv_ids == ids, f"{len(ids)} unique IDs; CSV rows {len(csv_ids)}; duplicates {dup[:5]}")

    texts = {}
    bad = []
    for key, stem in STEMS.items():
        p = os.path.join(args.papers, stem + ".txt")
        if not os.path.exists(p):
            bad.append(f"{p} missing (run get_papers.sh)")
            continue
        raw = open(p, "rb").read()
        if hashlib.sha256(raw).hexdigest() != ledger["sources"][key]["txt_sha256"]:
            bad.append(f"{key}: text hash differs")
        lines = raw.decode("utf-8").split("\n")
        pages, pg = [], 1
        for ln in lines:
            pages.append(pg)
            pg += ln.count("\f")
        texts[key] = ([ln.replace("\f", "") for ln in lines], pages)
    record("3_text_hashes", not bad, "; ".join(bad) or "5 of 5 pinned text layers match")
    if bad:
        finish()
        return

    abad = []
    for c in claims:
        lines, pages = texts[c["paper"]]
        a = c["anchor"]
        i = a["line"] - 1
        if not (0 <= i < len(lines)):
            abad.append(f"{c['id']}: line out of range")
            continue
        if pages[i] != a["page"]:
            abad.append(f"{c['id']}: page {a['page']} but line is on page {pages[i]}")
        if c["quote"] not in lines[i]:
            abad.append(f"{c['id']}: quote not on line {a['line']}")
        if c["type"] == "number" and c["value"] not in c["quote"]:
            abad.append(f"{c['id']}: value not in quote")
    record("4_anchors", not abad, f"{len(claims) - len(abad)}/{len(claims)} quotes found verbatim at the stated line and page" + (f"; {abad[:5]}" if abad else ""))

    idset = set(ids)
    missing = [(c["id"], t) for c in claims for t in c["depends_on"] + c["refers_to"] if t not in idset]
    graph = {c["id"]: list(c["depends_on"]) for c in claims}
    indeg = {k: 0 for k in graph}
    for k, vs in graph.items():
        for v in vs:
            if v in indeg:
                indeg[v] += 1
    queue = [k for k, d in indeg.items() if d == 0]
    seen = 0
    while queue:
        k = queue.pop()
        seen += 1
        for v in graph[k]:
            if v in indeg:
                indeg[v] -= 1
                if indeg[v] == 0:
                    queue.append(v)
    acyclic = seen == len(graph)
    n_edges = sum(len(v) for v in graph.values())
    record("5_dependency_graph", not missing and acyclic,
           f"{n_edges} depends_on edges, {sum(len(c['refers_to']) for c in claims)} refers_to edges; "
           f"dangling {len(missing)}; acyclic {acyclic}")

    links = [(c["id"], k) for c in claims for k in c["checks"]]
    if args.no_git:
        record("6_links", False, f"{len(links)} links NOT resolved (--no-git)")
    else:
        cache = {}
        lbad = []
        for cid, k in links:
            key = (k["commit"], k["path"])
            if key not in cache:
                r = git("cat-file", "-e", f"{k['commit']}^{{commit}}")
                if r.returncode != 0:
                    cache[key] = None
                else:
                    r2 = git("show", f"{k['commit']}:{k['path']}")
                    cache[key] = r2.stdout.decode("utf-8", "replace") if r2.returncode == 0 else None
            body = cache[key]
            if body is None:
                lbad.append(f"{cid}: {k['commit'][:7]}:{k['path']} not found")
            elif not re.search(r"(?<![\w.])" + re.escape(k["target"]) + r"(?![\w])", body):
                lbad.append(f"{cid}: target {k['target']} not in {k['path']}@{k['commit'][:7]}")
            if k["repo"] != "yoyoblair333-wq/clarke-validator-kit":
                lbad.append(f"{cid}: unexpected repo {k['repo']}")
        record("6_links", not lbad, f"{len(links) - len(lbad)}/{len(links)} links resolve to an existing file at the cited commit containing the target ID; {len(cache)} distinct files" + (f"; {lbad[:5]}" if lbad else ""))

    sbad = []
    for c in claims:
        v = [k["verdict"] for k in c["checks"]]
        if not v:
            exp = "unchecked"
        elif "not_reproduced" in v:
            exp = "not_reproduced"
        elif any(x in ("reproduced_exact", "reproduced_within_tolerance", "consistent") for x in v):
            exp = "checked"
        elif "not_run" in v:
            exp = "not_run"
        else:
            exp = "pending"
        if c["check_status"] != exp:
            sbad.append(c["id"])
        if c["check_status"] != "unchecked" and not c["checks"]:
            sbad.append(c["id"] + " (no link)")
    record("7_status_links", not sbad, f"{len(claims) - len(sbad)}/{len(claims)} statuses consistent; every non-unchecked status has a link" if not sbad else str(sbad[:5]))

    html = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    ext = re.findall(r"""(?:src|href)\s*=\s*["'](?:https?:)?//""", html) + re.findall(r"@import\s+url\(\s*['\"]?https?:", html) + re.findall(r"fetch\(", html)
    m = re.search(r'<script id="ledger-data" type="application/json">(.*?)</script>', html, re.S)
    same = False
    if m:
        emb = json.loads(m.group(1).replace("<\\/", "</"))
        same = [c["id"] for c in emb["claims"]] == ids and emb["claims"] == claims
    record("8_offline_page", not ext and same, f"external loads {len(ext)}; embedded ledger identical {same}")

    hbad = []
    for man in ("PREREGISTRATION.sha256", "MANIFEST.sha256"):
        p = os.path.join(HERE, man)
        if not os.path.exists(p):
            hbad.append(f"{man} missing")
            continue
        n = 0
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            h, fn = line.strip().split(None, 1)
            fn = fn.lstrip("*").removeprefix("./")
            fp = os.path.join(HERE, fn)
            if not os.path.exists(fp) or hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
                hbad.append(f"{man}: {fn}")
            n += 1
        results.setdefault("_counts", {})[man] = n
    record("9_hash_manifests", not hbad, "; ".join(hbad) or f"PREREGISTRATION.sha256 ({results['_counts']['PREREGISTRATION.sha256']} files) and MANIFEST.sha256 ({results['_counts']['MANIFEST.sha256']} files) match")
    finish()


def finish():
    results.pop("_counts", None)
    ok = all(v["pass"] for v in results.values())
    with open(os.path.join(HERE, "verify_results.json"), "w", encoding="utf-8") as f:
        json.dump({"all_pass": ok, "checks": results}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("ALL PASS" if ok else "SOME CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
