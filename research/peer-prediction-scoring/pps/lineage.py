"""Leak scan and MANIFEST.json.

    python -m pps.lineage leaks      -> data/leak_scan.json; exit 1 if any kit signing key or key-like secret
                                        appears anywhere in this folder (key values are never printed or saved)
    python -m pps.lineage manifest   -> MANIFEST.json (SHA-256 of every output, every code file, every input)
"""
import gzip
import hashlib
import json
import os
import re
import sys

from . import DATA, HERE, KIT_COMMIT

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
SECRET_PATTERNS = [re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"), re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
                   re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
                   re.compile(r"(?i)(private[_ ]?key|secret|api[_-]?key)\W{0,4}[:=]\W{0,4}(0x)?[0-9a-f]{64}")]
PRODUCERS = {
    "prereg.json": "written by hand before analysis (timestamped)", "precheck.json": "pps/build.py",
    "items.csv": "pps/build.py", "reports.csv": "pps/build.py", "validators.csv": "pps/build.py",
    "matrix.csv": "pps/analyze.py", "matrix_index.json": "pps/analyze.py", "scores.csv": "pps/analyze.py",
    "summary.json": "pps/analyze.py", "bootstrap.json": "pps/analyze.py", "verify_report.json": "verify.py",
    "live_run.json": "pps/live.py submit (studionet)", "leak_scan.json": "pps/lineage.py leaks",
    "genvm_lint.txt": "genvm-lint check",
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _keys(keys_path):
    out = []
    if os.path.exists(keys_path):
        for v in json.load(open(keys_path)).values():
            if isinstance(v, str):
                k = v.lower().removeprefix("0x")
                if len(k) >= 32:
                    out.append(k)
    return out


def leak_scan(folder=HERE, keys_path=KEYS):
    keys = _keys(keys_path)
    n = 0
    key_hits, pat_hits = [], []
    for root, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in fs:
            p = os.path.join(root, f)
            if os.path.abspath(p) == os.path.abspath(os.path.join(DATA, "leak_scan.json")):
                continue
            raw = open(p, "rb").read()
            if f.endswith(".gz"):
                raw = gzip.decompress(raw)
            txt = raw.decode("utf-8", "replace")
            low = txt.lower()
            n += 1
            rp = os.path.relpath(p, folder)
            if any(k in low for k in keys):
                key_hits.append(rp)
            if any(pt.search(txt) for pt in SECRET_PATTERNS):
                pat_hits.append(rp)
    return {"files": n, "keys_checked": len(keys), "key_hits": key_hits, "pattern_hits": pat_hits}


def manifest():
    outputs = []
    for root, dirs, fs in os.walk(DATA):
        dirs[:] = [d for d in dirs if d != "inputs"]
        for f in sorted(fs):
            p = os.path.join(root, f)
            rp = os.path.relpath(p, HERE)
            outputs.append({"path": rp, "sha256": sha256_file(p), "bytes": os.path.getsize(p),
                            "producer": PRODUCERS.get(f, "pps/live.py (raw studionet receipt)" if "/live/" in rp else "")})
    outputs.append({"path": "README.md", "sha256": sha256_file(os.path.join(HERE, "README.md")),
                    "bytes": os.path.getsize(os.path.join(HERE, "README.md")), "producer": "written from data/summary.json"})
    outputs.sort(key=lambda x: x["path"])
    code = []
    for d in ("pps", "contracts", "tests"):
        for f in sorted(os.listdir(os.path.join(HERE, d))):
            if f.endswith(".py"):
                code.append({"path": f"{d}/{f}", "sha256": sha256_file(os.path.join(HERE, d, f))})
    for f in ("verify.py", "reproduce.py", "requirements.txt", "pytest.ini"):
        code.append({"path": f, "sha256": sha256_file(os.path.join(HERE, f))})
    inputs = []
    for line in open(os.path.join(DATA, "inputs", "SHA256SUMS")):
        if line.strip() and not line.startswith("#"):
            h, rel = line.rstrip("\n").split("  ", 1)
            inputs.append({"path": "data/inputs/" + rel, "sha256": h})
    m = {"study": "research/peer-prediction-scoring", "kit_commit": KIT_COMMIT,
         "inputs_note": "copied by pps/snapshot.py from the kit's git objects at kit_commit (receipts-atlas: working tree)",
         "outputs": outputs, "code": code, "inputs": inputs, "input_count": len(inputs)}
    with open(os.path.join(HERE, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1)
    print(f"MANIFEST.json: {len(outputs)} outputs, {len(code)} code files, {len(inputs)} inputs")


def main(argv):
    if argv[:1] == ["manifest"]:
        manifest()
        return 0
    if argv[:1] == ["leaks"]:
        r = leak_scan()
        json.dump(r, open(os.path.join(DATA, "leak_scan.json"), "w"), indent=1)
        print(f"leak scan: {r['files']} files, {r['keys_checked']} keys checked, "
              f"{len(r['key_hits'])} key hits, {len(r['pattern_hits'])} pattern hits")
        return 1 if r["key_hits"] or r["pattern_hits"] else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
