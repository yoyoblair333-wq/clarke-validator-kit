"""MANIFEST.json (SHA-256 of every output and of every input receipt file) and the leak scan.

    python -m atlas.lineage manifest   -> MANIFEST.json
    python -m atlas.lineage leaks      -> exit 1 if any signing key (or key-like secret) is found; never prints one
"""
import gzip
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")

PRODUCERS = {
    "atlas.sqlite.gz": "atlas/build.py", "atlas_tx.csv.gz": "atlas/build.py", "atlas_rounds.csv.gz": "atlas/build.py",
    "atlas_seats.csv.gz": "atlas/build.py", "atlas_sources.csv.gz": "atlas/build.py",
    "field_coverage.json": "atlas/build.py", "inputs.json": "atlas/build.py",
    "discoveries.json": "atlas/analyze.py", "summary.json": "atlas/analyze.py",
    "disagreement_matrix.csv": "atlas/analyze.py", "claims.json": "atlas/claims.py",
    "live_run.json": "atlas/live.py submit (studionet)", "live_run_attempt1.json": "atlas/live.py submit (studionet)",
    "live_run_attempt2.json": "atlas/live.py submit (studionet)", "history.json": "atlas/live.py history (studionet)",
    "verify_report.json": "verify.py", "genvm_lint.txt": "genvm-lint check", "leak_scan.json": "atlas/lineage.py leaks",
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def manifest():
    inputs = json.load(open(os.path.join(DATA, "inputs.json")))
    files = []
    for root, _, fs in os.walk(DATA):
        for f in sorted(fs):
            p = os.path.join(root, f)
            rp = os.path.relpath(p, HERE)
            files.append({"path": rp, "sha256": sha256_file(p), "bytes": os.path.getsize(p),
                          "producer": PRODUCERS.get(f, "atlas/analyze.py (slices)" if "/slices/" in rp else "atlas/claims.py")})
    files.append({"path": "README.md", "sha256": sha256_file(os.path.join(HERE, "README.md")),
                  "bytes": os.path.getsize(os.path.join(HERE, "README.md")), "producer": "atlas/report.py"})
    files.sort(key=lambda x: x["path"])
    code = []
    for d in ("atlas", "contracts"):
        for f in sorted(os.listdir(os.path.join(HERE, d))):
            if f.endswith((".py", ".md")):
                p = os.path.join(HERE, d, f)
                code.append({"path": f"{d}/{f}", "sha256": sha256_file(p)})
    code.append({"path": "verify.py", "sha256": sha256_file(os.path.join(HERE, "verify.py"))})
    claims = json.load(open(os.path.join(DATA, "claims.json")))
    m = {"study": "research/receipts-atlas", "kit_commit": inputs["kit_commit"], "atlas_sha256": claims["atlas_sha256"],
         "atlas_root_rule": "sha256 of the sorted lines '<sha256>  <file>' over " + ", ".join(sorted(claims["atlas_files"])),
         "outputs": files, "code": code,
         "inputs": [{"path": i["path"], "sha256": i["sha256"], "bytes": i["bytes"], "records": i["records"]}
                    for i in inputs["inputs"]],
         "input_count": len(inputs["inputs"])}
    with open(os.path.join(HERE, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1)
    print(f"MANIFEST.json: {len(files)} outputs, {len(m['inputs'])} input files, atlas {m['atlas_sha256'][:12]}")


SECRET_PATTERNS = [re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"), re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
                   re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
                   re.compile(r"(?i)(private[_ ]?key|secret|api[_-]?key)\W{0,4}[:=]\W{0,4}(0x)?[0-9a-f]{64}")]


def _texts(folder):
    for root, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in fs:
            p = os.path.join(root, f)
            try:
                raw = open(p, "rb").read()
                if f.endswith(".gz"):
                    raw = gzip.decompress(raw)
            except OSError:
                continue
            yield os.path.relpath(p, folder), raw.decode("utf-8", "replace")


def leak_scan(folder=HERE, keys_path=KEYS):
    """-> {"files": n, "key_hits": [...paths], "pattern_hits": [...paths]}. Key values are never returned."""
    keys = []
    if os.path.exists(keys_path):
        for v in json.load(open(keys_path)).values():
            if isinstance(v, str):
                k = v.lower().removeprefix("0x")
                if len(k) >= 32:
                    keys.append(k)
    n = 0
    key_hits, pat_hits = [], []
    for rp, txt in _texts(folder):
        n += 1
        low = txt.lower()
        if any(k in low for k in keys):
            key_hits.append(rp)
        if any(p.search(txt) for p in SECRET_PATTERNS):
            pat_hits.append(rp)
    return {"files": n, "keys_checked": len(keys), "key_hits": key_hits, "pattern_hits": pat_hits}


def leak_scan_inputs(keys_path=KEYS):
    """The same scan over every input receipt file the atlas reads (at the pinned commit)."""
    sys.path.insert(0, HERE)
    from atlas import build
    keys = [v.lower().removeprefix("0x") for v in (json.load(open(keys_path)).values() if os.path.exists(keys_path) else [])
            if isinstance(v, str) and len(v) >= 32]
    n = 0
    key_hits, pat_hits = [], []
    for rp, blob in build.git_blobs():
        if rp.endswith(".gz"):
            try:
                blob = gzip.decompress(blob)
            except OSError:
                pass
        txt = blob.decode("utf-8", "replace")
        n += 1
        if any(k in txt.lower() for k in keys):
            key_hits.append(rp)
        if any(p.search(txt) for p in SECRET_PATTERNS):
            pat_hits.append(rp)
    return {"files": n, "keys_checked": len(keys), "key_hits": key_hits, "pattern_hits": pat_hits}


def main(argv):
    if argv[:1] == ["manifest"]:
        manifest()
        return 0
    if argv[:1] == ["leaks"]:
        r = leak_scan()
        print(f"leak scan: {r['files']} files, {r['keys_checked']} keys checked, "
              f"{len(r['key_hits'])} key hits, {len(r['pattern_hits'])} secret-pattern hits"
              + ("" if not (r["key_hits"] or r["pattern_hits"]) else f" in {r['key_hits'] + r['pattern_hits']}"))
        bad = bool(r["key_hits"] or r["pattern_hits"])
        ri = leak_scan_inputs()
        print(f"input receipts: {ri['files']} files, {ri['keys_checked']} keys checked, "
              f"{len(ri['key_hits'])} key hits, {len(ri['pattern_hits'])} secret-pattern hits"
              + ("" if not (ri["key_hits"] or ri["pattern_hits"]) else f" in {ri['key_hits'] + ri['pattern_hits']}"))
        with open(os.path.join(DATA, "leak_scan.json"), "w") as f:
            json.dump({"study_folder": {k: v for k, v in r.items()}, "input_receipts": ri}, f, indent=1)
        return 1 if bad or ri["key_hits"] or ri["pattern_hits"] else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
