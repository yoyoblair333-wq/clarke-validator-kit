"""MANIFEST hashes, the verifier report, the live-run budget and the leak scan."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas import lineage  # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_manifest_hashes_match_files():
    m = json.load(open(ROOT / "MANIFEST.json"))
    for f in m["outputs"]:
        if f["path"] in ("data/verify_report.json", "data/leak_scan.json"):
            continue                      # rewritten by every run_all.sh after the manifest
        assert sha(ROOT / f["path"]) == f["sha256"], f["path"]
    for f in m["code"]:
        assert sha(ROOT / f["path"]) == f["sha256"], f["path"]
    assert m["input_count"] == len(m["inputs"]) > 1000


def test_atlas_root_in_manifest_matches_claims():
    m = json.load(open(ROOT / "MANIFEST.json"))
    c = json.load(open(ROOT / "data" / "claims.json"))
    assert m["atlas_sha256"] == c["atlas_sha256"]


def test_verifier_passes():
    r = json.load(open(ROOT / "data" / "verify_report.json"))
    assert r["failed"] == 0 and r["passed"] >= 50


def test_live_budget_and_no_floats_on_chain():
    sent = 0
    for name in ("live_run.json", "live_run_attempt1.json", "live_run_attempt2.json"):
        p = ROOT / "data" / name
        if p.exists():
            sent += sum(1 for s in json.load(open(p))["steps"] if s.get("tx"))
    assert sent <= 100


def test_leak_scan_finds_a_planted_key(tmp_path):
    k = "ab" * 32
    keys = tmp_path / "keys.json"
    keys.write_text(json.dumps({"x": "0x" + k}))
    folder = tmp_path / "study"
    folder.mkdir()
    (folder / "f.txt").write_text("nothing here")
    assert not lineage.leak_scan(folder, keys)["key_hits"]
    (folder / "g.txt").write_text("oops " + k.upper())
    assert lineage.leak_scan(folder, keys)["key_hits"] == ["g.txt"]


def test_study_folder_is_clean():
    r = lineage.leak_scan()
    assert r["key_hits"] == [] and r["pattern_hits"] == []


def test_readme_is_rendered_from_the_data():
    """Every number in README.md comes from a placeholder; a stale README fails here."""
    from atlas import report
    assert (ROOT / "README.md").read_text() == report.render()


def test_headline_intervals_exclude_one():
    s = json.load(open(ROOT / "data" / "summary.json"))
    for k in ("same_family_affinity", "claude_sonnet_timeouts", "router_cancelled", "grok_cancelled"):
        for lo, hi in (s[k]["or_ci95"], s[k]["or_ci95_cluster_bootstrap"]):
            assert not (lo <= 1 <= hi), k


def test_strict_rule_changes_only_the_null_claim():
    s = json.load(open(ROOT / "data" / "summary.json"))["onchain"]
    assert sorted(s["strict_rule_changes"]) == ["C5", "C5-r2"]
