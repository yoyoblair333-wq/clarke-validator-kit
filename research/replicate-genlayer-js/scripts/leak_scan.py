"""Leak scan: fail if any file in this folder contains a private key.

usage: python3 -I scripts/leak_scan.py [folder]     (exit 0 = clean; prints only paths and line numbers, never matches)

Checks (1) every value in ~/.config/glkit/keys.json (all roles, with and without 0x), and
(2) generic patterns: "privateKey"/"private_key" assignments to 64-hex strings, and PEM private-key headers.
A bare 64-hex string is NOT flagged by itself: transaction hashes have the same shape.
"""
import json
import os
import pathlib
import re
import sys

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
GENERIC = [
    re.compile(r"(?i)(private[_-]?key|privkey|secret)[\"']?\s*[:=]\s*[\"']?(0x)?[0-9a-f]{64}\b"),
    re.compile(r"-----BEGIN (EC |RSA |OPENSSH )?PRIVATE KEY-----"),
]


def known_keys(path=KEYS):
    if not os.path.exists(path):
        return set()
    vals = set()
    for v in json.load(open(path)).values():
        if isinstance(v, str) and re.fullmatch(r"(0x)?[0-9a-fA-F]{64}", v):
            h = v[2:] if v.startswith("0x") else v
            vals.add(h.lower())
    return vals


def scan(root, keys=None):
    keys = known_keys() if keys is None else keys
    hits = []
    for p in sorted(pathlib.Path(root).rglob("*")):
        if not p.is_file() or {"node_modules", ".git", "__pycache__"} & set(p.parts):
            continue
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        low = text.lower()
        for k in keys:
            if k in low:
                hits.append((str(p), low[: low.index(k)].count("\n") + 1, "known key"))
        for rx in GENERIC:
            for m in rx.finditer(text):
                hits.append((str(p), text[: m.start()].count("\n") + 1, "generic pattern"))
    return hits


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else str(pathlib.Path(__file__).resolve().parent.parent)
    keys = known_keys()
    hits = scan(root, keys)
    for path, line, kind in hits:
        print(f"LEAK {kind}: {path}:{line}")
    print(f"leak scan: {len(keys)} known keys checked, {len(hits)} hits")
    sys.exit(1 if hits else 0)
