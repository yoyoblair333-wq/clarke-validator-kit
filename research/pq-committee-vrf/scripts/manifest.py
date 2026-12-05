#!/usr/bin/env python3
"""MANIFEST.json: SHA-256 of every file in this study (except the manifest, caches and js/node_modules).

    python3 scripts/manifest.py            write
    python3 scripts/manifest.py --check    compare; exit 1 and list every difference
"""
import hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", "node_modules", "artifacts"}
VOLATILE = {"MANIFEST.json", "data/headline_crosscheck.json", "data/offline/sim_timing.json"}


def current():
    files = {}
    for root, dirs, fs in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(fs):
            rel = os.path.relpath(os.path.join(root, fn), ROOT)
            if rel in VOLATILE or rel.endswith(".tmp"):
                continue
            files[rel] = hashlib.sha256(open(os.path.join(root, fn), "rb").read()).hexdigest()
    return files


def main():
    path = os.path.join(ROOT, "MANIFEST.json")
    now = current()
    if "--check" in sys.argv:
        old = json.load(open(path))["files"]
        bad = sorted(set(old) ^ set(now)) + sorted(k for k in set(old) & set(now) if old[k] != now[k])
        for b in bad:
            print("MANIFEST differs:", b)
        print("MANIFEST check: %d files, %d differences" % (len(old), len(bad)))
        return 1 if bad else 0
    json.dump({"schema": "manifest.v1", "algorithm": "sha256", "files": now}, open(path, "w"), indent=1, sort_keys=True)
    print("MANIFEST.json:", len(now), "files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
