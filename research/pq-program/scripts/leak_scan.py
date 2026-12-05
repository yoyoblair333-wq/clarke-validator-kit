"""Scan this folder for any secret held in ~/.config/glkit/keys.json (and the generic 64-hex private-key pattern
next to a key-like word), plus a wording scan of the public files. Prints counts only, never a secret.
Exit 1 on any hit."""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.path.expanduser("~/.config/glkit/keys.json")
# SHA-256 prefixes of words that must not appear in public files (kept hashed so the scan does not contain them)
BANNED_SHA = {'053ea4804ef1bb33', '1225ae6c1ae69dcb', '29a8825bd242f143', '3ea125d0bff386e6', '3f3af1ecebbd1410',
              '5d72436256ada538', '60965168ce762e94', '7d3194f79e645c42', '94a168d2da574b00', 'bf24385098410391',
              'c70eca6b0f88f44d', 'c857d09db23e6822', 'd298391b07433318', 'da7f739f62719846', 'fc5a1047f5919892'}


def secrets():
    out = set()
    if not os.path.exists(KEYS):
        return out

    def walk(x, key=None):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) and not re.search(r"address|note|label|role|name", str(key or ""), re.I):
            out.add(x.lower().removeprefix("0x"))
    walk(json.load(open(KEYS)))
    return {s for s in out if len(s) >= 16}


def files():
    for root, dirs, fs in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in fs:
            yield os.path.join(root, f)


def main():
    sec = secrets()
    hits = words = scanned = 0
    for p in files():
        rel = os.path.relpath(p, HERE)
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        scanned += 1
        low = txt.lower()
        n = sum(1 for s in sec if s in low)
        if re.search(r"(private[_ ]?key|secret)\W{0,5}[\"':= ]+(0x)?[0-9a-f]{64}", low):
            n += 1
        if n:
            print(f"secret: {rel}: {n} hit(s)")
        hits += n
        for tok in set(re.findall(r"[a-z]+", low)):
            if hashlib.sha256(tok.encode()).hexdigest()[:16] in BANNED_SHA:
                words += 1
                print(f"wording: {rel}: flagged token #{words}")
    print(f"leak scan: {scanned} files, {len(sec)} candidate secrets, {hits} secret hits, {words} wording hits")
    return 1 if hits or words else 0


if __name__ == "__main__":
    sys.exit(main())
