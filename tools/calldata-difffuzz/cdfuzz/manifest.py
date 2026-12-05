"""Write MANIFEST.json: SHA-256 of every tracked file (code, data, contracts) plus pins and seeds."""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cdfuzz.pins import SOURCES, PYPI, NPM, NPM_TARBALL_SHA256  # noqa: E402

SKIP_DIRS = {"work", "private", "__pycache__", ".pytest_cache", "v0216", "target"}
SKIP_FILES = {"MANIFEST.json", "PRIVATE-NOTES.md", "PRIVATE-DISCLOSURE.md", "verify.json"}


def files():
    for d, dirs, fs in os.walk(ROOT):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(fs):
            if f in SKIP_FILES or f.endswith(".pyc"):
                continue
            yield os.path.relpath(os.path.join(d, f), ROOT)


def build():
    return {"schema": "calldata-difffuzz.manifest.v1",
            "seeds": {"C1": 20261204, "C2": 20261205, "E1": 20261206},
            "sources": {k: {"tag": v["tag"], "commit": v["commit"]} for k, v in SOURCES.items()},
            "pypi": PYPI, "npm": NPM, "npm_tarball_sha256": NPM_TARBALL_SHA256,
            "files": {p: hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() for p in files()}}


if __name__ == "__main__":
    m = build()
    json.dump(m, open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1, sort_keys=True)
    print("MANIFEST.json: %d files" % len(m["files"]))
