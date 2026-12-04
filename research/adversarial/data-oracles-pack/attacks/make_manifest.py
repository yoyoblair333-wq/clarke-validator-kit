#!/usr/bin/env python3
"""Write MANIFEST.json: SHA-256 of every file in this pack (except MANIFEST.json, results/verify.txt and
caches) and of the external read-only inputs the attacks use (the integrations' captured answers)."""
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT.parents[2]
SKIP = {"MANIFEST.json", "results/verify.txt", "live/live_run.log"}
EXTERNAL = ["integrations/glgov/tests/captured.json", "integrations/glsports/tests/captured.json",
            "integrations/glrwa/tests/fixtures/tether_pagedata.json.gz",
            "integrations/glrwa/tests/fixtures/ustb_nav_2026-11.json.gz",
            "integrations/glrwa/tests/fixtures/hashnote_usyc_rounds.json.gz",
            "integrations/glrwa/tests/fixtures/tusd_live_1.json.gz"]
PRODUCED = {"results/raw/observations.jsonl": "run_all.sh: ADVPACK_RECORD=1 pytest attacks/",
            "results/raw/original_suites.json": "attacks/run_original_suites.py",
            "results/attacks.json": "attacks/collect.py", "results/attacks.csv": "attacks/collect.py",
            "live/run.json": "live/live_run.py (studionet)", "patches/glgov.diff": "patches/make_patched.py",
            "patches/glrwa.diff": "patches/make_patched.py", "patches/glsports.diff": "patches/make_patched.py",
            "patches/glevidence.diff": "patches/make_patched.py"}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def files():
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT).as_posix()
        if p.is_file() and "__pycache__" not in rel and ".pytest_cache" not in rel and rel not in SKIP \
                and not rel.endswith(".tmp"):
            yield rel, p


def build():
    out = {"files": {}, "external_inputs": {}}
    for rel, p in files():
        e = {"sha256": sha(p)}
        if rel in PRODUCED:
            e["produced_by"] = PRODUCED[rel]
        out["files"][rel] = e
    for rel in EXTERNAL:
        out["external_inputs"]["../../../" + rel] = sha(KIT / rel)
    return out


if __name__ == "__main__":
    (ROOT / "MANIFEST.json").write_text(json.dumps(build(), indent=1, sort_keys=True) + "\n")
    print("MANIFEST.json written")
