#!/usr/bin/env python3
"""Remove host-specific details from the CPython and Direct Mode outputs before they are committed.

    python3 -I scripts/redact_host.py

Two Environment-class fields describe the measuring machine, not Python:
  B25_filesystem.environ_keys   the names of the host's environment variables
  M00_environment.path          contains the absolute path of the checkout (Direct Mode)
The first is replaced by "<redacted: N host environment variable names>"; in the second the
checkout path prefix is replaced by "<checkout>". Environment fields are never compared
(PREREGISTRATION.md section 3), so no result changes. Each run_meta.json keeps the sha256 of
the payload before redaction (payload_sha256_before_redaction) and of the committed file.
The WASI and studionet outputs are not touched.
"""
import ast
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECKOUT = os.path.dirname(os.path.dirname(ROOT))


def redact(path):
    raw = open(path, encoding="utf-8").read()
    d = json.loads(raw)
    changed = False
    fs = d.get("B25_filesystem", {})
    v = fs.get("environ_keys")
    if isinstance(v, str) and not v.startswith("<redacted"):
        n = len(ast.literal_eval(v)) if v.startswith("[") else 0
        fs["environ_keys"] = "<redacted: %d host environment variable names>" % n
        changed = True
    m = d.get("M00_environment", {})
    if isinstance(m.get("path"), str) and CHECKOUT in m["path"]:
        m["path"] = m["path"].replace(CHECKOUT, "<checkout>")
        changed = True
    if not changed:
        return None
    out = json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    open(path, "w", encoding="utf-8").write(out)
    return hashlib.sha256(raw.encode()).hexdigest(), hashlib.sha256(out.encode()).hexdigest()


for col in ("cpython", "direct", "v2/cpython", "v2/direct"):
    base = os.path.join(ROOT, "data", col)
    meta_p = os.path.join(base, "run_meta.json")
    meta = json.load(open(meta_p))
    for r in meta["runs"]:
        if r["mode"] != "behaviour":
            continue
        res = redact(os.path.join(base, "behaviour_run%d.json" % r["run"]))
        if res:
            r["payload_sha256_before_redaction"], r["payload_sha256"] = res
            print(col, r["run"], "redacted")
    for r in meta["runs"]:
        if CHECKOUT in r.get("stderr_tail", ""):
            r["stderr_tail"] = r["stderr_tail"].replace(CHECKOUT, "<checkout>")
    json.dump(meta, open(meta_p, "w"), indent=1, sort_keys=True)
