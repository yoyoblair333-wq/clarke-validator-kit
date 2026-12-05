#!/usr/bin/env python3
"""Scan this folder for any live secret of the study. Prints counts only, never a secret.

Secrets: the "pqvrf" master in ~/.config/glkit/keys.json and every secret derived from it (sender key, the 48
validators' VRF keys and the outsider key; the onion seeds are public by construction, see pqvrf/keys.py), plus every other value in keys.json, in hex,
lower and upper case, in plain and gzip files.   python3 scripts/leak_scan.py   (exit 0 = clean)
"""
import gzip, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqvrf import keys  # noqa: E402

SKIP = {"__pycache__", ".pytest_cache", ".venv", "node_modules"}


def main():
    secs = set(keys.all_secrets())
    if os.path.exists(keys.KEYS):
        for v in json.load(open(keys.KEYS)).values():
            if isinstance(v, str) and len(v.removeprefix("0x")) >= 32:
                secs.add(v.lower().removeprefix("0x"))
    if not secs:
        print("leak scan: no keys.json role 'pqvrf' on this machine; nothing to scan for (skipped)")
        return 0
    secs = [s.lower().encode() for s in secs]
    hits = files = 0
    for root, dirs, fs in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for fn in fs:
            p = os.path.join(root, fn)
            blob = open(p, "rb").read()
            if p.endswith(".gz"):
                blob = gzip.decompress(blob)
            low = blob.lower()
            files += 1
            for s in secs:
                if s in low:
                    hits += 1
                    print("HIT in", os.path.relpath(p, ROOT))
    print("leak scan: %d secrets x %d files, %d hits" % (len(secs), files, hits))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
