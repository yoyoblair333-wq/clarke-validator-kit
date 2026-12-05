"""Leak scan: (1) no private key from ~/.config/glkit/keys.json (any role) and no keyword-style secret
assignment appears in any file of this folder, raw data included; (2) no public text file says how the
work was produced (assistant or tool names, process words). Study-subject model IDs such as
'claude-sonnet-5.5' or 'gemini-3.5-flash-lite' are allowed. Prints counts and file names only, never a key.

    python -m sfx.leakscan        exit 1 on any finding; writes data/leak_scan.json
"""
import gzip
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
KEYWORD = re.compile(r"(private[_ ]?key|secret|mnemonic|api[_-]?key)\s*[\"']?\s*[:=]\s*[\"']?(0x)?[0-9a-fA-F]{40,}", re.I)
WORDING = re.compile(r"\b(chatgpt|openai assistant|claude(?![-/])|gemini(?![-/])|copilot|ai assistant|llm assistant|"
                     r"subagent|sub-agent|coordinator|workflow|(?<!user-)agent|session|brief)\b", re.I)
SKIP = {"__pycache__", ".pytest_cache", "artifacts"}
WORDING_EXT = (".md", ".py", ".ini", ".sh", ".txt")
WORDING_SKIP = {os.path.join("sfx", "leakscan.py"), os.path.join("tests", "test_leak_scan.py")}


def known_keys():
    try:
        vals = json.load(open(KEYS)).values()
    except (OSError, ValueError):
        return set()
    out = set()
    for v in vals:
        s = str(v).lower()
        s = s[2:] if s.startswith("0x") else s
        if len(s) >= 64:
            out.add(s)
    return out


def scan(root=ROOT):
    keys = known_keys()
    found = {"known_key": [], "keyword_assignment": [], "wording": []}
    files = 0
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP]
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root)
            if rel == os.path.join("data", "leak_scan.json"):
                continue
            try:
                text = gzip.open(p, "rt", encoding="utf-8", errors="ignore").read() if f.endswith(".gz") else \
                    open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            files += 1
            low = text.lower()
            if any(k in low for k in keys):
                found["known_key"].append(rel)
            if KEYWORD.search(text):
                found["keyword_assignment"].append(rel)
            if f.endswith(WORDING_EXT) and rel not in WORDING_SKIP:
                hits = sorted({m.group(0).lower() for m in WORDING.finditer(text)})
                if hits:
                    found["wording"].append(rel + ": " + ", ".join(hits))
    return {"files_scanned": files, "keys_checked": len(keys), "findings": {k: sorted(v) for k, v in found.items()},
            "result": "PASS" if not any(found.values()) else "FAIL",
            "note": "64-hex strings are expected (transaction hashes, SHA-256); only the key file's own values count."}


def main():
    r = scan()
    with open(os.path.join(ROOT, "data", "leak_scan.json"), "w") as f:
        json.dump(r, f, indent=1, sort_keys=True)
        f.write("\n")
    print("leak scan: %s (%d files, %d keys checked)%s" % (r["result"], r["files_scanned"], r["keys_checked"],
                                                         "" if r["result"] == "PASS" else " " + json.dumps(r["findings"])))
    return 0 if r["result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
