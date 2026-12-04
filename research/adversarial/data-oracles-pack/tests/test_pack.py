"""Pack integrity: targets are the integrations' code, patched/ is reproducible, MANIFEST hashes
recompute, every catalogued attack was observed on both targets, and the integrations' own suites
pass on the patched code except for the documented, intended changes."""
import hashlib
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT.parents[2]
sys.path.insert(0, str(ROOT / "attacks"))
from catalogue import ATTACKS  # noqa: E402

UPSTREAM = {
    "glgov.py": "glgov/glgov.py", "src_indexed_clauses.py": "glgov/src/indexed_clauses.py",
    "glgov_indexed_clauses.py": "glgov/contracts/indexed_clauses.py", "glrwa.py": "glrwa/glrwa.py",
    "src_reserve_covenant.py": "glrwa/src/reserve_covenant.py", "glrwa_reserve_covenant.py": "glrwa/contracts/reserve_covenant.py",
    "glsports.py": "glsports/glsports.py", "src_fan_pool.py": "glsports/src/fan_pool.py",
    "glsports_fan_pool.py": "glsports/contracts/fan_pool.py", "glevidence.py": "glevidence/glevidence.py",
    "glshield.py": "glevidence/vendor/glshield.py", "src_evidence_court.py": "glevidence/src/evidence_court.py",
    "glevidence_evidence_court.py": "glevidence/contracts/evidence_court.py",
}


@pytest.mark.parametrize("name", sorted(UPSTREAM))
def test_target_is_byte_identical_to_the_integration(name):
    up = KIT / "integrations" / UPSTREAM[name]
    if not up.exists():
        pytest.skip("integration not present")
    assert (ROOT / "targets" / name).read_bytes() == up.read_bytes()


def test_patched_is_reproducible():
    r = subprocess.run([sys.executable, str(ROOT / "patches" / "make_patched.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_targets_rebuild_from_their_sources():
    sys.path.insert(0, str(ROOT / "patches"))
    import make_patched as m
    files = {p.name: p.read_text() for p in (ROOT / "targets").glob("*.py")}
    for name, text in m.inline(files).items():
        assert text == (ROOT / "targets" / name).read_text(), name


def test_manifest_hashes():
    man = json.loads((ROOT / "MANIFEST.json").read_text())
    for rel, e in man["files"].items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == e["sha256"], rel
    for rel, h in man["external_inputs"].items():
        assert hashlib.sha256((ROOT / rel).resolve().read_bytes()).hexdigest() == h, rel


def test_every_attack_observed_on_both_targets():
    raw = [json.loads(x) for x in (ROOT / "results" / "raw" / "observations.jsonl").read_text().splitlines()]
    seen = {(d["attack"], d["target"]) for d in raw}
    assert len(raw) == len(seen) == 2 * len(ATTACKS)
    for aid in ATTACKS:
        assert (aid, "original") in seen and (aid, "patched") in seen


def test_original_suites_on_patched_code():
    d = json.loads((ROOT / "results" / "raw" / "original_suites.json").read_text())
    for name, r in d.items():
        assert r["original_code"]["failed"] == 0, name
        assert r["unexpected_failures"] == [], name
        assert set(r["patched_code"]["failed_tests"]) == set(r["expected_changes"]), name
