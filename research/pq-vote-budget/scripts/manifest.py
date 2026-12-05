"""Write MANIFEST.json: SHA-256 of every file in this folder except the manifest itself."""
import hashlib
import json
import os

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
    with open(os.path.join(HERE, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1)
    print(f"MANIFEST.json: {len(m)} files")
