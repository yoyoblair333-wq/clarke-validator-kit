"""Copy every input this study reads into data/inputs/ and write data/inputs/SHA256SUMS.

    python -m pps.snapshot

The four gold-labelled studies are read from the kit's git objects at the pinned commit (never the working
tree, because other studies are being written while this one runs). The receipts atlas was not yet committed
at that commit, so its two seat/source tables are copied from the working tree and pinned by SHA-256.
After this step, nothing in the study reads outside its own folder.
"""
import hashlib
import os
import shutil
import subprocess

from . import INPUTS, KIT_COMMIT, HERE

KIT = os.path.abspath(os.path.join(HERE, "..", ".."))

GIT_FILES = {
    "jury-vs-single": ["data/seats.jsonl", "data/items.jsonl", "data/runs.jsonl", "data/tx/"],
    "judge-bias-replication": ["data/seats.csv", "data/cases.json", "data/runs.jsonl", "data/tx/"],
    "multilingual-consensus": ["data/runs.jsonl", "data/cases/", "data/tx/"],
    "prediction-market-resolution": ["data/results.csv", "data/questions.json", "data/tx/"],
    "token-verification-benchmark": ["data/results.csv", "data/live_run.json"],
}
WORKTREE_FILES = {"receipts-atlas": ["data/atlas_seats.csv.gz", "data/atlas_sources.csv.gz", "data/summary.json"]}


def git_ls(prefix):
    out = subprocess.run(["git", "-C", KIT, "ls-tree", "-r", "--name-only", KIT_COMMIT, prefix],
                         capture_output=True, check=True).stdout.decode().split("\n")
    return [p for p in out if p]


def git_blob(path):
    return subprocess.run(["git", "-C", KIT, "show", f"{KIT_COMMIT}:{path}"], capture_output=True, check=True).stdout


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def main():
    if os.path.isdir(INPUTS):
        shutil.rmtree(INPUTS)
    sums = []
    for study, items in GIT_FILES.items():
        for it in items:
            for p in git_ls(f"research/{study}/{it}"):
                rel = p.removeprefix("research/")
                blob = git_blob(p)
                dst = os.path.join(INPUTS, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as f:
                    f.write(blob)
                sums.append((sha256(blob), rel))
    for study, items in WORKTREE_FILES.items():
        for it in items:
            src = os.path.join(KIT, "research", study, it)
            blob = open(src, "rb").read()
            rel = f"{study}/{it}"
            dst = os.path.join(INPUTS, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(blob)
            sums.append((sha256(blob), rel))
    sums.sort(key=lambda x: x[1])
    with open(os.path.join(INPUTS, "SHA256SUMS"), "w") as f:
        f.write(f"# kit commit {KIT_COMMIT} (git objects); receipts-atlas from the working tree\n")
        for h, rel in sums:
            f.write(f"{h}  {rel}\n")
    print(f"snapshot: {len(sums)} files into data/inputs/")


def check():
    """-> list of (path, problem). Empty if every input matches SHA256SUMS."""
    bad = []
    for line in open(os.path.join(INPUTS, "SHA256SUMS")):
        if line.startswith("#") or not line.strip():
            continue
        h, rel = line.rstrip("\n").split("  ", 1)
        p = os.path.join(INPUTS, rel)
        if not os.path.exists(p):
            bad.append((rel, "missing"))
        elif sha256(open(p, "rb").read()) != h:
            bad.append((rel, "changed"))
    return bad


if __name__ == "__main__":
    main()
