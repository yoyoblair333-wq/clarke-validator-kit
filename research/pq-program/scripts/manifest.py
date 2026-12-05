"""Write (default) or check (--check) MANIFEST.json: SHA-256 of every file in this folder except the manifest."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build():
    out = {}
    for root, dirs, fs in os.walk(HERE):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".pytest_cache"))
        for f in sorted(fs):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, HERE)
            if rel == "MANIFEST.json":
                continue
            out[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return dict(sorted(out.items()))


if __name__ == "__main__":
    m = build()
    path = os.path.join(HERE, "MANIFEST.json")
    if "--check" in sys.argv:
        old = json.load(open(path))
        bad = sorted(k for k in set(m) | set(old) if m.get(k) != old.get(k))
        for k in bad:
            print("MANIFEST mismatch:", k)
        print(f"MANIFEST check: {len(m)} files, {len(bad)} mismatches")
        sys.exit(1 if bad else 0)
    with open(path, "w") as f:
        json.dump(m, f, indent=1)
        f.write("\n")
    print(f"MANIFEST.json: {len(m)} files")
