"""Evidence lineage: MANIFEST.json lists every data and output file with its SHA-256, the script
that produced it and the files it was produced from (with their hashes). tests/test_manifest.py
recomputes every hash.

    python -m glmorph.manifest          rewrite MANIFEST.json
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))

# output -> (producer, inputs). Paths relative to tools/glmorph; "kit:" paths relative to the kit root.
LINEAGE = {
    "seeds/seeds.json": ("scripts/build_seeds.py",
                         ["kit:research/jury-vs-single/data/items.jsonl",
                          "kit:research/equivalence-benchmark/scripts/corpus.py",
                          "kit:integrations/proposalguard/data/dataset.json"]),
    "subjects/SOURCES.json": ("copied by hand; hashes checked by tests/test_manifest.py",
                              ["subjects/jury_judge.py", "subjects/eq_bench.py", "subjects/proposal_guard.py",
                               "subjects/lib/glshield.py", "subjects/lib/proposalguard.py",
                               "subjects/registry.json", "subjects/signatures.json"]),
    "data/runs.jsonl": ("scripts/live_run.py (studionet)", ["seeds/seeds.json", "subjects/jury_judge.py",
                                                           "subjects/eq_bench.py", "subjects/proposal_guard.py"]),
    "data/deployments.json": ("scripts/live_run.py (studionet)", ["subjects/jury_judge.py", "subjects/eq_bench.py",
                                                                 "subjects/proposal_guard.py"]),
    "data/run_log.txt": ("scripts/live_run.py (console output)", []),
    "data/observations.csv": ("scripts/analyze.py", ["seeds/seeds.json", "data/runs.jsonl", "data/tx/"]),
    "data/scored.csv": ("scripts/analyze.py", ["seeds/seeds.json", "data/runs.jsonl", "data/tx/"]),
    "data/codelayer.json": ("scripts/analyze.py", ["seeds/seeds.json", "subjects/jury_judge.py", "subjects/eq_bench.py",
                                                   "subjects/lib/proposalguard.py", "subjects/lib/glshield.py"]),
    "data/summary.json": ("scripts/analyze.py", ["seeds/seeds.json", "data/runs.jsonl", "data/tx/", "data/deployments.json"]),
    "data/verify.json": ("verify.py (independent re-derivation)", ["seeds/seeds.json", "data/runs.jsonl", "data/tx/",
                                                                   "data/summary.json"]),
    "data/leak_scan.json": ("scripts/leak_scan.py", []),
}


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def path_of(p):
    return os.path.join(KIT, p[4:]) if p.startswith("kit:") else os.path.join(ROOT, p)


def dir_sha(path):
    """Hash of a directory: SHA-256 over 'name sha256' lines of its files, sorted."""
    lines = ["%s %s" % (n, file_sha(os.path.join(path, n))) for n in sorted(os.listdir(path))
             if os.path.isfile(os.path.join(path, n))]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), len(lines)


def any_sha(p):
    full = path_of(p)
    if p.endswith("/"):
        return dir_sha(full)[0]
    return file_sha(full)


def build():
    files = {}
    for out, (producer, inputs) in LINEAGE.items():
        full = path_of(out)
        if not os.path.exists(full):
            continue
        files[out] = {"sha256": file_sha(full), "bytes": os.path.getsize(full), "producer": producer,
                      "inputs": {i: any_sha(i) for i in inputs if os.path.exists(path_of(i))}}
    txd = os.path.join(ROOT, "data", "tx")
    if os.path.isdir(txd):
        d, n = dir_sha(txd)
        files["data/tx/"] = {"sha256": d, "files": n, "producer": "scripts/live_run.py (trimmed get_transaction records)",
                             "inputs": {}, "per_file": {f: file_sha(os.path.join(txd, f)) for f in sorted(os.listdir(txd))}}
    for f in ("README.md", "verify.py", "scripts/analyze.py", "scripts/live_run.py", "glmorph/relations.py",
              "glmorph/runner.py", "glmorph/receipts.py", "glmorph/stats.py", "glmorph/codelayer.py"):
        if os.path.exists(os.path.join(ROOT, f)):
            files.setdefault("code:" + f, {"sha256": file_sha(os.path.join(ROOT, f))})
    return {"tool": "glmorph", "hash": "sha256", "note": "README.md is hashed last-written; run `python -m glmorph.manifest` "
            "after editing any listed file.", "files": files}


def main():
    m = build()
    with open(os.path.join(ROOT, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1, sort_keys=True)
    print("MANIFEST.json:", len(m["files"]), "entries")


if __name__ == "__main__":
    sys.exit(main())
