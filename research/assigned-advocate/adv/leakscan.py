"""Scan every file of this study folder for key material from the kit key file. Never prints a key.

    python -m adv.leakscan        writes data/leak_scan.json; exit 1 on any hit
"""
import gzip
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
SKIP = {"__pycache__", ".pytest_cache"}
GENERIC = re.compile(r"(?i)(private[_ -]?key|secret|api[_-]?key|mnemonic)\s*[\"']?\s*[:=]\s*[\"']?(0x)?[0-9a-f]{64}")


def texts():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for f in files:
            p = os.path.join(d, f)
            if os.path.relpath(p, ROOT) == os.path.join("data", "leak_scan.json"):
                continue
            if f.endswith(".gz"):
                yield p, gzip.open(p, "rt", encoding="utf-8", errors="replace").read()
            else:
                yield p, open(p, "rb").read().decode("utf-8", "replace")


def secrets():
    if not os.path.exists(KEYS):
        return []
    out = []
    for v in json.load(open(KEYS)).values():
        s = str(v).lower()
        out += [s, s[2:] if s.startswith("0x") else s]
    return [s for s in set(out) if len(s) >= 64]


def scan():
    sec = secrets()
    files = hits = generic = 0
    for p, t in texts():
        files += 1
        low = t.lower()
        hits += any(s in low for s in sec)
        generic += bool(GENERIC.search(t))
    return {"files_scanned": files, "keys_checked": len(sec) // 1, "key_file_present": bool(sec),
            "files_with_key_material": hits, "files_with_generic_secret_assignment": generic}


def main():
    r = scan()
    with open(os.path.join(ROOT, "data", "leak_scan.json"), "w") as f:
        json.dump(r, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps(r))
    return 1 if r["files_with_key_material"] or r["files_with_generic_secret_assignment"] else 0


if __name__ == "__main__":
    sys.exit(main())
