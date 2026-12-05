"""Copy the inputs this study reads from the kit at one pinned commit (git objects, never the working tree),
and scan every sibling study's Python source for the equivalence-principle calls that let a validator's
model read the leader's output.

    python3 scripts/snapshot.py            -> data/inputs/*, data/inputs/SOURCES.json, data/inputs/source_scan.json

KIT_REF overrides the commit. Nothing here reads a vote: the source scan and the copies are made before
any outcome is looked at.
"""
import hashlib
import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
REF = os.environ.get("KIT_REF", "92f0506")
OUT = os.path.join(ROOT, "data", "inputs")

FILES = {
    "atlas_tx.csv.gz": "research/receipts-atlas/data/atlas_tx.csv.gz",
    "atlas_rounds.csv.gz": "research/receipts-atlas/data/atlas_rounds.csv.gz",
    "atlas_seats.csv.gz": "research/receipts-atlas/data/atlas_seats.csv.gz",
    "eqbench_runs.jsonl": "research/equivalence-benchmark/data/runs.jsonl",
    "eqbench_pilot_runs.jsonl": "research/equivalence-benchmark/data/pilot_runs.jsonl",
    "eqbench_deployments.json": "research/equivalence-benchmark/data/deployments.json",
    "league_season1.json": "research/greybox-league/live/season1.json",
    "league_corpus.json": "research/greybox-league/attacks/corpus.json",
    "comparator_run.json": "research/comparator-greyboxing/live/run.json",
    "fee_runs.jsonl": "research/fee-estimate-accuracy/data/runs.jsonl",
    "glmorph_deployments.json": "tools/glmorph/data/deployments.json",
    "seats_gold.csv": "research/decorrelated-consensus/data/seats_gold.csv",
}

# A call that hands the leader's output to the validator's model.
SIGHTED = re.compile(r"(prompt_comparative|prompt_non_comparative)\s*\(")
BLIND = re.compile(r"(strict_eq|run_nondet_unsafe|run_nondet)\s*\(")


def git(*a, binary=False):
    r = subprocess.run(["git", "-C", KIT, *a], capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode()


def main():
    os.makedirs(OUT, exist_ok=True)
    commit = git("rev-parse", REF).strip()
    src = {"kit_commit": commit, "files": {}}
    for name, path in FILES.items():
        b = git("show", f"{commit}:{path}", binary=True)
        open(os.path.join(OUT, name), "wb").write(b)
        src["files"][name] = {"from": path, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
    # source scan: per study folder, which equivalence calls appear in non-test Python files
    scan = {}
    for top in ("research", "tools", "integrations"):
        for p in git("ls-tree", "-r", "--name-only", commit, top).split("\n"):
            if not p.endswith(".py") or "/tests/" in p or "/test_" in p or "anchoring-or-agreement" in p:
                continue
            study = "/".join(p.split("/")[:2])
            text = git("show", f"{commit}:{p}", binary=True).decode("utf-8", "replace")
            code = "\n".join(line.split("#", 1)[0] for line in text.split("\n"))   # drop comments
            # docstrings mention principle names; count only lines that look like calls on gl.*
            sighted = sorted({m.group(1) for m in SIGHTED.finditer(code)
                              if "gl.eq_principle." in code[max(0, m.start() - 20):m.start()]})
            blind = sorted({m.group(1) for m in BLIND.finditer(code)
                            if "gl." in code[max(0, m.start() - 20):m.start()]})
            if sighted or blind:
                s = scan.setdefault(study, {"sighted_calls": {}, "blind_calls": {}})
                if sighted:
                    s["sighted_calls"][p] = sighted
                if blind:
                    s["blind_calls"][p] = blind
    json.dump(src, open(os.path.join(OUT, "SOURCES.json"), "w"), indent=1, sort_keys=True)
    json.dump({"kit_commit": commit, "studies": scan}, open(os.path.join(OUT, "source_scan.json"), "w"),
              indent=1, sort_keys=True)
    print(commit, len(src["files"]), "files;", len(scan), "studies scanned")


if __name__ == "__main__":
    main()
