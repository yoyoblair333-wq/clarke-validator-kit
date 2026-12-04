#!/usr/bin/env python3
"""Extract every cited excerpt from pinned public GenLayer repos and copy the kit's
saved chain data, then write MANIFEST.json with SHA-256 of every saved file.

Usage: python3 scripts/fetch_sources.py WORKDIR
WORKDIR must hold clones named genvm, genlayer-studio, genlayer-docs (run_all.sh
makes them). Each clone is checked out at the commit pinned in data/citations.json.
"""
import hashlib, json, pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
KIT = HERE.parent  # research/
CLONE = {"genvm": "genvm", "studio": "genlayer-studio", "docs": "genlayer-docs"}
# Saved kit data used as on-chain evidence (chain 4221 scans made earlier by this kit).
KIT_FILES = [
    "full-history/data/stats.json",
    "chain-census/data/census.json",
    "upgrade-keys/data/upgrades.csv",
    "upgrade-keys/data/facets.csv",
    "appeal-window/data/stats.json",
]
# Docs changelog files whose first-commit date we record (docs date, not release date).
DATED = ["content/validators/changelog/v0.5.14.mdx", "content/validators/changelog/v0.6.0.mdx",
         "content/validators/changelog/v0.6.1.mdx"]


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True).stdout


def main(work):
    work = pathlib.Path(work)
    spec = json.loads((HERE / "data/citations.json").read_text())
    out = HERE / "data/sources/code"
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"note": "SHA-256 of every saved source excerpt and kit data file. Recomputed by tests/test_manifest.py.",
                "repos": spec["repos"], "excerpts": {}, "kit_data": {}, "docs_dates": {}}
    for name, r in spec["repos"].items():
        repo = work / CLONE[name]
        git(repo, "checkout", "-q", r["commit"])
        head = git(repo, "rev-parse", "HEAD").strip()
        assert head == r["commit"], (name, head)
    for c in spec["citations"]:
        repo = work / CLONE[c["repo"]]
        src = repo / c["path"]
        lines = src.read_text().splitlines()
        hits = [i for i, l in enumerate(lines) if c["anchor"] in l]
        assert hits, f"{c['id']}: anchor not found"
        i = hits[0]
        a, b = max(0, i - c["before"]), min(len(lines), i + c["after"] + 1)
        body = "\n".join(f"{n + 1:>5}  {lines[n]}" for n in range(a, b))
        for q in c["quotes"]:
            assert q in body, f"{c['id']}: quote missing: {q}"
        hdr = (f"# {c['id']}  {spec['repos'][c['repo']]['url']}\n# commit {spec['repos'][c['repo']]['commit']}\n"
               f"# file {c['path']}  lines {a + 1}-{b}\n# file sha256 {sha(src)}\n")
        p = out / f"{c['id']}.txt"
        p.write_text(hdr + body + "\n")
        manifest["excerpts"][c["id"]] = {"file": f"data/sources/code/{c['id']}.txt", "repo": c["repo"],
                                         "path": c["path"], "lines": [a + 1, b], "sha256": sha(p),
                                         "source_file_sha256": sha(src)}
    kd = HERE / "data/sources/kit"
    for f in KIT_FILES:
        dst = kd / f.replace("/", "__")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(KIT / f, dst)
        manifest["kit_data"][f] = {"file": str(dst.relative_to(HERE)), "sha256": sha(dst)}
    for f in DATED:
        log = git(work / "genlayer-docs", "log", "--diff-filter=A", "--format=%H %cI", "--", f).strip().splitlines()
        h, d = log[-1].split()
        manifest["docs_dates"][f] = {"first_commit": h, "committed": d}
    (HERE / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"{len(manifest['excerpts'])} excerpts, {len(manifest['kit_data'])} kit files")


if __name__ == "__main__":
    main(sys.argv[1])
