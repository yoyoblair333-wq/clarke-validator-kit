"""Scan this folder for any secret the study handled. Prints counts only, never a secret.

Secrets checked: every value in ~/.config/glkit/keys.json (all roles), and every key derived from the
pqreg-demo master (the 9 classical demo keys and the seeds of every demo post-quantum key), in hex,
upper and lower case, inside plain and gzip files.

    python3 scripts/leak_scan.py          exit 0 = clean
"""
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqreg import keys as K  # noqa: E402

LABELS = ["v1a", "v1b", "v1c", "v1d", "v2a", "v2b", "v2x", "v2y", "v3a", "v3b", "v3c", "v3d", "v4a"]


def secrets_list():
    out = []
    if os.path.exists(K.KEYS):
        for v in json.load(open(K.KEYS)).values():
            if isinstance(v, str):
                out.append(v)
            elif isinstance(v, dict) and v.get("private_key"):
                out.append(str(v["private_key"]))
        keys = json.load(open(K.KEYS))
        if K.ROLE in keys:
            m = bytes.fromhex(keys[K.ROLE])
            for label in ["admin"] + ["owner%d" % i for i in range(1, 5)] + ["operator%d" % i for i in range(1, 5)]:
                out.append(K.derive_secp(m, "demo/" + label))
            for lab in LABELS:
                for scheme in ("LMS-SHA256", "ML-DSA-44", "SLH-DSA-SHA2-128s"):
                    base = "pq/%s/demo/%s" % (scheme, lab)
                    for part, n in (("/seed", 32), ("/xi", 32), ("/sk_seed", 32), ("/sk_prf", 32)):
                        out.append(K.derive(m, base + part, n).hex())
                        out.append(K.derive(m, base + part, n).hex()[:48])   # M24 / n=16 truncations
                        out.append(K.derive(m, base + part, n).hex()[:32])
    return sorted({s.lower().removeprefix("0x") for s in out if len(s.removeprefix("0x")) >= 32})


def main():
    secs = [s.encode() for s in secrets_list()]
    hits = 0
    files = 0
    for root, dirs, fs in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", ".venv")]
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
