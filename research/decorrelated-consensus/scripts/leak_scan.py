"""Scan every file in the study folder for any private key held in ~/.config/glkit/keys.json (with and without
0x, any case). Prints and saves only counts, never key material."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")


def main():
    if not os.path.exists(KEYS):
        out = {"keys_checked": 0, "files_scanned": 0, "hits": 0, "note": "no keys file on this machine"}
    else:
        keys = json.load(open(KEYS))
        needles = set()
        for v in keys.values():
            h = str(v).lower().removeprefix("0x")
            if len(h) >= 32:
                needles.add(h)
        hits = 0
        n = 0
        for d, _, fs in os.walk(ROOT):
            for f in fs:
                p = os.path.join(d, f)
                if os.path.relpath(p, ROOT) == "data/leak_scan.json":
                    continue
                try:
                    t = open(p, "rb").read().decode("utf-8", "ignore").lower()
                except OSError:
                    continue
                n += 1
                hits += sum(1 for k in needles if k in t)
        out = {"keys_checked": len(needles), "files_scanned": n, "hits": hits}
    json.dump(out, open(os.path.join(ROOT, "data", "leak_scan.json"), "w"), indent=1)
    print(out)
    return out["hits"]


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
