#!/usr/bin/env python3
"""Evidence lineage and leak scan for this folder.

    python sbtools/lineage.py manifest     write MANIFEST.json (SHA-256, size, producer, inputs of every output)
    python sbtools/lineage.py check        recompute every hash in MANIFEST.json; exit 1 on a mismatch
    python sbtools/lineage.py leaks        scan the folder for any private key from the key file

Standard library only."""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
SKIP = {"__pycache__", ".pytest_cache", ".git"}

# output -> (producer, inputs). Paths relative to this folder; "../.." paths are other kit folders,
# read-only inputs of the calibration (see vbtools/corpus.py).
CORPUS = ["../../" + p for p in __import__("json").load(open(os.path.join(ROOT, "data", "corpus_inputs.json")))] \
    if os.path.exists(os.path.join(ROOT, "data", "corpus_inputs.json")) else []
RULES = [
    ("contracts/verdict_bond.py", "python build.py", ["src/verdict_bond.py", "verdictbond.py", "../glshield/glshield.py"]),
    ("data/corpus_inputs.json", "python calibrate.py", ["vbtools/corpus.py"]),
    ("data/verdicts.csv", "python calibrate.py", ["calibrate.py", "vbtools/corpus.py", "vbtools/receipts.py", "verdictbond.py"] + CORPUS),
    ("data/calibration.json", "python calibrate.py", ["calibrate.py", "vbtools/corpus.py", "vbtools/receipts.py", "verdictbond.py"] + CORPUS),
    ("data/live_run.json", "scripts/live_run.py open|bonds|appeal|settle (studionet)", ["contracts/verdict_bond.py", "vbtools/cases.py", "vbtools/receipts.py"]),
    ("data/tx/*.json", "scripts/live_run.py bonds|fetch (studionet gen_getTransactionByHash, signature fields dropped)", ["data/live_run.json"]),
    ("data/summary.json", "python evaluate.py", ["data/calibration.json", "data/live_run.json", "data/tx/*.json", "vbtools/cases.py"]),
    ("data/verify_report.json", "python verify.py", ["data/summary.json", "data/live_run.json", "data/tx/*.json"] + CORPUS),
    ("docs/LIVE_EVIDENCE.md", "python vbtools/evidence.py", ["data/live_run.json", "data/summary.json"]),
]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def expand(pattern):
    return sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, pattern)))


def entry(path, producer, inputs):
    full = os.path.join(ROOT, path)
    ins = []
    for i in inputs:
        for q in expand(i):
            ins.append({"path": q, "sha256": sha(os.path.join(ROOT, q))})
    return {"path": path, "sha256": sha(full), "size": os.path.getsize(full), "produced_by": producer, "inputs": ins}


def manifest():
    files = []
    for pattern, producer, inputs in RULES:
        for p in expand(pattern):
            files.append(entry(p, producer, inputs))
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    man = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kit_commit_before_this_folder": commit,
           "files": files}
    with open(os.path.join(ROOT, "MANIFEST.json"), "w") as f:
        json.dump(man, f, indent=1)
        f.write("\n")
    return man


def check():
    man = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    bad = []
    for e in man["files"]:
        for x in [e] + e["inputs"]:
            p = os.path.join(ROOT, x["path"])
            if not os.path.exists(p) or sha(p) != x["sha256"]:
                bad.append(x["path"])
    return sorted(set(bad))


def leaks(folder=ROOT, keys_path=KEYS):
    """Relative paths of files holding a private key from the key file, or a 64-hex string next to
    the words key/secret/private. Never returns or prints the key itself."""
    secrets_ = []
    if os.path.exists(keys_path):
        for v in json.load(open(keys_path)).values():
            if isinstance(v, str):
                h = v.lower().removeprefix("0x")
                if len(h) == 64:
                    secrets_.append(h)
    pat = re.compile(r"(private|secret|priv_?key)[^\n]{0,40}(0x)?[0-9a-fA-F]{64}", re.I)
    hits = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            p = os.path.join(root, n)
            try:
                t = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            if any(s in t.lower() for s in secrets_) or pat.search(t):
                hits.append(os.path.relpath(p, folder))
    return hits


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "manifest":
        print(len(manifest()["files"]), "files in MANIFEST.json")
    elif cmd == "check":
        b = check()
        print("mismatches:", b or "none")
        sys.exit(1 if b else 0)
    elif cmd == "leaks":
        h = leaks()
        print("files with a key:", h or "none")
        sys.exit(1 if h else 0)
    else:
        print(__doc__)
