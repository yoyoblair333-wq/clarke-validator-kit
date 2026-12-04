#!/usr/bin/env python3
"""Re-fetch the pinned sources and report whether each still has the pinned SHA-256 (network).
Writes nothing unless --update is given.   python tools/fetch_sources.py [--update]"""
import hashlib
import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
UA = "erc8004-validator-kit/1.0 (+https://github.com/yoyoblair333-wq/clarke-validator-kit)"


def main(update):
    m = json.loads((ROOT / "data" / "sources" / "SOURCES.json").read_text())
    changed = 0
    for name, f in m["files"].items():
        body = urllib.request.urlopen(urllib.request.Request(f["url"], headers={"User-Agent": UA}), timeout=60).read()
        h = hashlib.sha256(body).hexdigest()
        same = h == f["sha256"]
        changed += not same
        print(("same    " if same else "CHANGED ") + name)
        if update and not same:
            (ROOT / "data" / "sources" / name).write_bytes(body)
            f["sha256"] = h
    if update and changed:
        (ROOT / "data" / "sources" / "SOURCES.json").write_text(json.dumps(m, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main("--update" in sys.argv))
