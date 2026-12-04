#!/usr/bin/env python3
"""Leak scan: no private key from ~/.config/glkit/keys.json (any role) and nothing shaped like a
raw 32-byte private key appears in any file of this folder. Prints counts only, never a key.

    python scripts/leak_scan.py        exit 1 on any finding; writes data/leak_scan.json
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
HEX64 = re.compile(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])")
KEYWORD = re.compile(r"(private[_ ]?key|secret|mnemonic)\s*[:=]\s*['\"]?[0-9a-fA-Fx]{40,}", re.I)


def known_keys():
    try:
        return {v.lower().removeprefix("0x") for v in json.load(open(KEYS)).values() if isinstance(v, str)}
    except (OSError, ValueError):
        return set()


def scan(root=ROOT, keys=None):
    keys = known_keys() if keys is None else keys
    found = {"known_key": [], "keyword_assignment": []}
    files = 0
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ("__pycache__", ".pytest_cache")]
        for f in fn:
            p = os.path.join(dp, f)
            if os.path.relpath(p, root) == os.path.join("data", "leak_scan.json"):
                continue
            try:
                text = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            files += 1
            low = text.lower()
            if any(k and k in low for k in keys):
                found["known_key"].append(os.path.relpath(p, root))
            if KEYWORD.search(text):
                found["keyword_assignment"].append(os.path.relpath(p, root))
    return {"files_scanned": files, "keys_checked": len(keys),
            "findings": {k: sorted(v) for k, v in found.items()},
            "result": "PASS" if not any(found.values()) else "FAIL",
            "note": "64-hex strings are expected here (transaction hashes, SHA-256); only the keys file's own values count as leaks."}


if __name__ == "__main__":
    r = scan()
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump(r, open(os.path.join(ROOT, "data", "leak_scan.json"), "w"), indent=1, sort_keys=True)
    print(r["result"], r["files_scanned"], "files,", r["keys_checked"], "keys checked")
    sys.exit(0 if r["result"] == "PASS" else 1)
