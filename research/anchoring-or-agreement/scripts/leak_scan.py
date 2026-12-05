"""Scan every file in this folder for any private key held in ~/.config/glkit/keys.json (with and without 0x,
any case), and every text file outside data/inputs/ for wording the kit's public-file rule excludes.
Prints and saves only counts, never key material."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
TEXT = (".py", ".md", ".json", ".csv", ".txt", ".ini")
# Model names under study (for example claude-sonnet-5.5) are fine; these words are not used in public files.
WORDING = re.compile(r"\b(chatgpt|copilot|claude(?![-_]sonnet)|session|agent|coordinator|brief|workflow)\b", re.I)


def files():
    for d, _, fs in os.walk(ROOT):
        if "__pycache__" in d or ".pytest_cache" in d:
            continue
        for f in fs:
            p = os.path.join(d, f)
            if os.path.relpath(p, ROOT) != "data/leak_scan.json":
                yield p


def main():
    needles = set()
    if os.path.exists(KEYS):
        for v in json.load(open(KEYS)).values():
            h = str(v).lower().removeprefix("0x")
            if len(h) >= 32:
                needles.add(h)
    key_hits = wording_hits = n = 0
    for p in files():
        t = open(p, "rb").read().decode("utf-8", "ignore")
        n += 1
        low = t.lower()
        key_hits += sum(1 for k in needles if k in low)
        rel = os.path.relpath(p, ROOT)
        if rel.endswith(TEXT) and not rel.startswith("data/inputs/") and rel != "scripts/leak_scan.py":
            wording_hits += len(WORDING.findall(t))
    out = {"keys_file_present": os.path.exists(KEYS), "keys_checked": len(needles), "files_scanned": n,
           "key_hits": key_hits, "wording_hits": wording_hits}
    json.dump(out, open(os.path.join(ROOT, "data", "leak_scan.json"), "w"), indent=1)
    print(out)
    return key_hits + wording_hits


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
