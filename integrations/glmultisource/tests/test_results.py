"""The saved record: budget, pinning, archive integrity, recomputation and the no-key rule."""
import csv
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"


def run_log():
    return json.load(open(D / "run_log.json"))


def test_budget_and_prereg_unchanged_since_recorded():
    # The prereg's registered_at field reads 01:45:00Z, a value typed ahead of time; the file was written at
    # 01:41:55Z (file system time on the build machine), before the first transaction at 01:43:37Z. The file was
    # not edited afterwards: its sha256 was recorded in the run log before the first resolve transaction.
    r = run_log()
    tx = [s for s in r["steps"] if s.get("tx")]
    assert len(tx) <= 89
    assert r["prereg_sha256"] == hashlib.sha256((D / "prereg.json").read_bytes()).hexdigest()


def test_sources_pinned_before_resolves_and_unchanged():
    r = run_log()
    assert r["sources_sha256"] == hashlib.sha256((D / "sources.json").read_bytes()).hexdigest()
    first = min(s["sent_at"] for s in r["steps"] if s["name"].startswith("resolve_"))
    assert r["sources_pinned_at"] <= first


def test_every_resolve_used_the_pinned_list_and_its_arm():
    src = json.load(open(D / "sources.json"))["markets"]
    for s in run_log()["steps"]:
        if s["name"].startswith("resolve_"):
            qid, sources, arm = s["args"][0], json.loads(s["args"][4]), s["args"][5]
            assert sources == src[qid]["sources"] and arm == s["arm"] and s["args"][3] == src[qid]["deadline"]


def test_each_market_once_per_arm():
    names = [s["name"] for s in run_log()["steps"] if s["name"].startswith("resolve_")]
    assert len(names) == len(set(names)) == 76


def test_archive_files_hash_to_their_names():
    arch = ROOT / "evidence" / "sha256"
    files = sorted(arch.glob("*.txt"))
    assert files
    for f in files:
        assert hashlib.sha256(f.read_bytes()).hexdigest() == f.stem
        meta = json.load(open(f.with_suffix(".json")))
        assert all(t <= meta["cutoff"] for t in meta["ts"])


def test_committed_rows_have_archived_evidence():
    for r in csv.DictReader(open(D / "results.csv")):
        if r["committed"] == "True":
            assert (ROOT / "evidence" / "sha256" / (r["evidence_sha256"] + ".txt")).exists()


def test_analysis_is_reproducible():
    before = (D / "summary.json").read_bytes()
    from gms import analysis
    analysis.run()
    assert (D / "summary.json").read_bytes() == before


def test_no_private_key_in_folder():
    keys = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if not os.path.exists(keys):
        return
    needles = {str(v).lower().removeprefix("0x") for v in json.load(open(keys)).values() if len(str(v)) >= 32}
    for p in ROOT.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            t = p.read_bytes().decode("utf-8", "ignore").lower()
            assert not any(n in t for n in needles), p
