"""Capture second-method inputs from the git clones (no JSON parsing of report history).

Usage: python3 scripts/crosscheck_capture.py <dir-with-clones> <out-dir>
Writes data/crosscheck/<repo>.json with:
  index_now: id -> status from the head `index.json` (a different file from the reports),
  pickaxe: for each frozen class regex, the report files whose diff text in `evidence` history
           adds or removes a line matching it (git log -G), i.e. claims that ever carried it.
"""
import json
import os
import subprocess
import sys

REPOS = ["post-quantum-signatures", "pq-evm-blueprints", "verified-ethereum", "keccak-proving"]
# git's -G takes POSIX extended regex; these mirror the frozen Python classes for the error field.
PICK = {
    "RATE_LIMIT": r'"error": ?".*(-32029|[Rr]ate limit)',
    "AMBIGUOUS": r'"error": ?"Ambiguous broadcast for journal stage',
    "BASE_MOVED": r'"error": ?".*(PR changed|Canonical PR changed|Stale PR expired|rebase and sign)',
    "STORAGE_BUDGET": r'"error": ?".*daily snapshot storage budget',
}


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout


def main(src, out):
    for name in REPOS:
        repo = os.path.join(src, name)
        idx = json.loads(git(repo, "show", "origin/evidence:index.json"))
        res = {"evidence_head": git(repo, "rev-parse", "origin/evidence").strip(),
               "index_now": {e["id"]: e.get("status") for e in idx.get("entries", [])}, "pickaxe": {}}
        for cls, rx in PICK.items():
            log = git(repo, "log", "--format=", "--name-only", "-G", rx, "origin/evidence", "--", "reports/")
            res["pickaxe"][cls] = sorted({l[len("reports/"):-len(".json")] for l in log.splitlines() if l.startswith("reports/")})
        with open(os.path.join(out, "data", "crosscheck", name + ".json"), "w") as fh:
            json.dump(res, fh, indent=1, sort_keys=True)
        print(name, len(res["index_now"]), {k: len(v) for k, v in res["pickaxe"].items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
