#!/usr/bin/env python3
"""Leak scan: no private key may appear in this folder.

Looks for (1) the exact value of every key in ~/.config/glkit/keys.json (all roles, with and
without 0x), (2) the private keys of anvil's first ten public dev accounts (public, but they have
no business in committed files either), (3) PEM private-key blocks and `private_key = 0x<64 hex>`
style assignments. Prints only file names and a short reason, never the value. Exit 1 on a hit."""
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIP_DIRS = {"out", "cache", "__pycache__", "node_modules", ".pytest_cache"}
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ASSIGN = re.compile(r"(?i)(private[_ ]?key|secret[_ ]?key|mnemonic_phrase)\s*[:=]\s*[\"']?(0x)?[0-9a-f]{64}\b")


def secrets():
    out = {}
    if os.path.exists(KEYS):
        for role, v in json.load(open(KEYS)).items():
            v = str(v).lower().removeprefix("0x")
            out[v] = f"glkit key ({role})"
    try:
        sys.path.insert(0, str(ROOT))
        from app.evm import dev_account
        for i in range(10):
            out[dev_account(i).key.hex().removeprefix("0x").lower()] = f"anvil dev key #{i}"
    except Exception:
        pass
    return out


def scan(root=ROOT):
    sec = secrets()
    hits = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or set(p.relative_to(root).parts) & SKIP_DIRS:
            continue
        try:
            t = p.read_text(errors="ignore").lower()
        except Exception:
            continue
        for v, what in sec.items():
            if v and v in t:
                hits.append((str(p.relative_to(root)), what))
        if re.search(r"-----begin (?:ec |rsa )?private key-----", t):
            hits.append((str(p.relative_to(root)), "PEM private key"))
        if ASSIGN.search(t):
            hits.append((str(p.relative_to(root)), "private-key assignment"))
    return hits, len(sec)


if __name__ == "__main__":
    hits, n = scan()
    for f, why in hits:
        print("LEAK", f, why)
    print(f"leak scan: {len(hits)} hit(s); checked {n} known secret values")
    sys.exit(1 if hits else 0)
