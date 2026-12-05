"""Release checks: leak scan (no key material from ~/.config/glkit/keys.json in any file of this folder; no
wording about how the work was produced) and the SHA-256 MANIFEST.

    python -m glweather.release leakscan
    python -m glweather.release manifest
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
SKIP = {"__pycache__", ".pytest_cache"}
# Product and model names are this tool's subject and appear in data; these patterns are about authorship.
BANNED = [r"\bClaude\b(?!\s+(credits|Fable|Opus|Sonnet))", r"\bChatGPT\b(?!\s+conversations)", r"\bCopilot\b", r"\bsub-?agents?\b",
          r"\bcoordinator\b", r"\bbrief(ing)?\b", r"\bworkflow\b", r"\bsession(s)?\b", r"\bgenerated (by|with) (an )?AI\b",
          r"\bLLM-written\b", r"\bassistant\b"]
ALLOW_FILES = {os.path.join("glweather", "release.py")}   # holds the patterns themselves


def files():
    for d, dirs, fs in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for f in fs:
            p = os.path.join(d, f)
            yield os.path.relpath(p, ROOT), p


def read_text(p):
    raw = open(p, "rb").read()
    if p.endswith(".gz"):
        import gzip
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def leakscan():
    secrets = []
    if os.path.exists(KEYS):
        for v in json.load(open(KEYS)).values():
            if isinstance(v, str) and len(v) >= 32:
                secrets.append(v.lower().removeprefix("0x"))
    hits_key, hits_word = [], []
    n = 0
    for rel, p in files():
        if rel == os.path.join("data", "leak_scan.json"):
            continue
        n += 1
        txt = read_text(p)
        low = txt.lower()
        if any(s in low for s in secrets):
            hits_key.append(rel)          # path only; the value is never printed
        if rel in ALLOW_FILES:
            continue
        for pat in BANNED:
            case = 0 if ("Claude" in pat or "ChatGPT" in pat) else re.I
            for m in re.finditer(pat, txt, flags=case):
                hits_word.append({"file": rel, "match": m.group(0)})
    out = {"files_scanned": n, "key_values_checked": len(secrets), "files_with_key_material": hits_key,
           "authorship_wording": hits_word[:50], "clean": not hits_key and not hits_word}
    json.dump(out, open(os.path.join(ROOT, "data", "leak_scan.json"), "w"), indent=1)
    return out


def manifest():
    entries = []
    for rel, p in sorted(files()):
        if rel == "MANIFEST.json":
            continue
        entries.append({"path": rel, "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "bytes": os.path.getsize(p)})
    atlas = os.path.abspath(os.path.join(ROOT, "..", "..", "research", "receipts-atlas", "data"))
    inputs = [{"path": "research/receipts-atlas/data/" + f, "sha256": hashlib.sha256(open(os.path.join(atlas, f), "rb").read()).hexdigest()}
              for f in ("atlas_tx.csv.gz", "atlas_rounds.csv.gz", "atlas_seats.csv.gz", "summary.json")]
    out = {"tool": "tools/glweather", "author": "3books / ForeignRiches Capital, Clarke validator operator",
           "inputs_read_only": inputs, "files": entries}
    json.dump(out, open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    return len(entries)


if __name__ == "__main__":
    if sys.argv[1:] == ["leakscan"]:
        r = leakscan()
        print(json.dumps({k: r[k] for k in ("files_scanned", "key_values_checked", "clean")}), r["files_with_key_material"], r["authorship_wording"][:10])
        sys.exit(0 if r["clean"] else 1)
    elif sys.argv[1:] == ["manifest"]:
        print(manifest(), "files")
    else:
        sys.exit(__doc__)
