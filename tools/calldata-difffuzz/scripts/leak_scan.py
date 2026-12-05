#!/usr/bin/env python3
"""Fail if any private key (or its 0x-less form) stored in ~/.config/glkit/keys.json appears in any file
under this tool (work/ included). Prints only file names and role counts, never a key."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")


def main():
    if not os.path.exists(KEYS):
        print("leak scan: no keys.json, nothing to compare")
        return 0
    secrets = set()
    for v in json.load(open(KEYS)).values():
        if isinstance(v, str) and len(v.removeprefix("0x")) >= 32:
            secrets.add(v.removeprefix("0x").lower().encode())
    hits, n = [], 0
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in ("node_modules", "rs-target", ".git")]
        for f in files:
            p = os.path.join(d, f)
            try:
                blob = open(p, "rb").read().lower()
            except OSError:
                continue
            n += 1
            if any(s in blob for s in secrets):
                hits.append(os.path.relpath(p, ROOT))
    print("leak scan: %d files, %d keys compared, %d hits %s" % (n, len(secrets), len(hits), hits))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
