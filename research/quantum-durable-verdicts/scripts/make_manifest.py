#!/usr/bin/env python3
"""Write MANIFEST.json: SHA-256 and size of every file under data/ and of the code that
produced it. tests/test_data.py and verify.py recompute the hashes."""
import hashlib, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", "signer_state"}


def files():
    for top in ("data", "contracts", "qdv", "scripts", "tests"):
        for d, dirs, fs in os.walk(os.path.join(ROOT, top)):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for f in sorted(fs):
                if f.endswith((".pyc", ".tmp")):
                    continue
                yield os.path.relpath(os.path.join(d, f), ROOT)
    yield "verify.py"
    yield "run_all.sh"


def main():
    out = {"about": "SHA-256 of every data, contract and code file. verify.py and tests/test_data.py recompute them. "
                    "data/signer_state/ (next unused LMS leaf per key) is excluded because signing changes it.",
           "files": {}}
    for p in files():
        b = open(os.path.join(ROOT, p), "rb").read()
        out["files"][p] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
    json.dump(out, open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1, sort_keys=True)
    print(len(out["files"]), "files")


if __name__ == "__main__":
    main()
