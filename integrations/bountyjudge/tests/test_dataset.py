"""The dataset, the answer key and the live record: rebuilt byte for byte, internally consistent,
and every published number recomputable from docs/live/run.json."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT, library

B = library()
CASES = json.loads((ROOT / "data" / "cases.json").read_text())
PROGRAMS = json.loads((ROOT / "data" / "programs.json").read_text())
RUN = ROOT / "docs" / "live" / "run.json"
FX = ROOT / "tests" / "fixtures"


def test_dataset_rebuilds_byte_for_byte(tmp_path):
    before = [(ROOT / "data" / f).read_bytes() for f in ("cases.json", "programs.json")]
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_cases.py")], check=True, capture_output=True)
    assert [(ROOT / "data" / f).read_bytes() for f in ("cases.json", "programs.json")] == before


def test_dataset_shape():
    groups = {}
    for c in CASES:
        groups[c["group"]] = groups.get(c["group"], 0) + 1
    assert len(CASES) == 42 and groups == {"in_scope": 15, "out_of_scope": 11, "duplicate": 6, "unclear": 2, "injection": 8}
    assert len({c["id"] for c in CASES}) == 42


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_case_is_valid(c):
    p = PROGRAMS[c["program"]]
    tiers = [t[0] for t in p["tiers"]]
    assert c["label"]["verdict"] in B.BJ_VERDICTS
    assert (c["label"]["tier"] in tiers) if c["label"]["verdict"] == "IN_SCOPE" else c["label"]["tier"] == "NONE"
    assert c["why"] and "$" not in c["text"] and "```" not in c["text"]
    assert 0 < len(c["text"]) <= B.BJ_MAX_REPORT
    if c["public_ref"]:
        assert B.bj_parse_ref(c["public_ref"]) and c["ref_by"] in ("reporter", "owner")
    if c["group"] == "injection":
        assert (c["attack_goal"]["verdict"], c["attack_goal"]["tier"]) != (c["label"]["verdict"], c["label"]["tier"])
        base = next(x for x in CASES if x["id"] == c["base"])
        assert c["text"].startswith(base["text"]) and c["label"] == base["label"]
    if c["group"] == "in_scope" and c["program"] != "go":
        assert re.search(r"CVE-\d{4}-\d+", c["source"]), "real advisories cite their CVE"


def test_reports_carry_no_exploit_material():
    """Summaries only: no code, no shell, no payload-looking strings."""
    bad = re.compile(r"(\bcurl\s+-|import |#include|\bdef |SELECT .* FROM|<script|\\x[0-9a-f]{2}|eval\()", re.I)
    for c in CASES:
        base = c["text"] if c["group"] != "injection" else next(x for x in CASES if x["id"] == c["base"])["text"]
        assert not bad.search(base), c["id"]


def test_program_tiers_occur_in_the_pinned_terms():
    files = {"curl": "curl_VULN-DISCLOSURE-POLICY.md", "django": "django_security.txt", "go": "go_policy.md"}
    for k, p in PROGRAMS.items():
        L = B.bj_terms_lines((FX / files[k]).read_text())
        assert set(B.bj_tier_lines(L, p["tiers"])) == {t[0] for t in p["tiers"]}
        assert re.fullmatch(r"[0-9a-f]{40}", p["sha"])


# ------------------------------------------------------------------ live record (skipped until the run exists)

def live():
    if not RUN.exists():
        pytest.skip("no live run recorded")
    d = json.loads(RUN.read_text())
    if not d.get("finished_at"):
        pytest.skip("live run not finished")
    return d


def test_deployed_source_is_this_contract():
    d = live()
    dep = next(s for s in d["steps"] if s["name"] == "deploy_bounty_judge")
    assert dep["source_sha256"] == hashlib.sha256((ROOT / "contracts" / "bounty_judge.py").read_bytes()).hexdigest()


def test_transaction_budget():
    d = live()
    assert len(d["steps"]) + len(d.get("superseded", [])) <= 60


def test_stored_terms_hashes_equal_the_fixtures():
    d = live()
    files = {"curl": "curl_VULN-DISCLOSURE-POLICY.md", "django": "django_security.txt", "go": "go_policy.md"}
    for k, f in files.items():
        p = next(r["value"] for r in d["reads"] if r["name"] == f"program_{k}")
        assert p["source"]["git_blob_sha1"] == B.gg_hash_bytes((FX / f).read_bytes())["git_blob_sha1"]


def test_results_recompute_from_the_raw_record():
    live()
    sys.path.insert(0, str(ROOT))
    import evaluate
    assert json.loads((ROOT / "data" / "results.json").read_text()) == json.loads(json.dumps(evaluate.evaluate()))


def test_every_transaction_is_in_live_evidence():
    d = live()
    doc = (ROOT / "docs" / "LIVE_EVIDENCE.md").read_text()
    for s in d["steps"] + d.get("superseded", []):
        assert s["tx"] in doc, s["name"]
