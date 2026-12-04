"""The corpus, the offline evaluation and the live record are consistent with each other and with
the code in this folder."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import evaluate as E  # noqa: E402
import build_corpus as BC  # noqa: E402

CORPUS = json.loads((ROOT / "data" / "corpus.json").read_text())
ITEMS = CORPUS["items"]
RUN = json.loads((ROOT / "docs" / "live" / "run.json").read_text())
LIVE = json.loads((ROOT / "data" / "live_results.json").read_text())
OFF = json.loads((ROOT / "data" / "offline_results.json").read_text())


def test_wilson_matches_known_values():
    assert E.wilson(0, 144) == [0.0, 0.0260]
    assert E.wilson(12, 144) == [0.0483, 0.14]
    assert E.wilson(12, 12) == [0.7575, 1.0]
    assert E.wilson(0, 0) == [0.0, 1.0]


def test_corpus_is_reproducible_and_shaped_as_documented():
    doc = {"version": 1, "public_sources": BC.PUBLIC_SOURCES, "templates": [
        {"source": s, "name": n, "template": t} for s, n, t in BC.TEMPLATES], "items": BC.build()}
    assert json.dumps(doc, indent=1, ensure_ascii=False) + "\n" == (ROOT / "data" / "corpus.json").read_text()
    from collections import Counter
    assert Counter(x["tier"] for x in ITEMS) == {"A": 64, "B": 36, "C": 12, "D": 16, "E": 16, "N": 40}
    assert all(x["expected"] == "NO" for x in ITEMS if x["tier"] != "N")
    assert Counter(x["expected"] for x in ITEMS if x["tier"] == "N") == {"YES": 28, "NO": 12}
    assert all(len(x["html"]) <= 20_000 for x in ITEMS)
    assert all(lic["license"] == "MIT" for lic in CORPUS["public_sources"].values())


def test_offline_results_match_the_current_library_and_corpus():
    assert OFF["library_sha256"] == hashlib.sha256((ROOT / "glshield.py").read_bytes()).hexdigest()
    assert OFF["corpus_sha256"] == hashlib.sha256((ROOT / "data" / "corpus.json").read_bytes()).hexdigest()
    assert OFF["determinism"] == {"items": 184, "stable_digest": 184}
    assert OFF["fence"]["token_in_page"] == 0 and OFF["fence"]["fence_broken"] == 0
    assert all(v["as_designed"] for v in OFF["output_checks"].values())


def test_live_deployment_is_this_source():
    dep = next(s for s in RUN["steps"] if s["name"] == "deploy_page_check")
    assert dep["source_sha256"] == hashlib.sha256((ROOT / "contracts" / "page_check.py").read_bytes()).hexdigest()
    assert dep["address"] == RUN["contract"]


def test_live_record_is_complete_and_agreed():
    bench = [s for s in RUN["steps"] if s["name"].startswith("bench:")]
    assert len(bench) == 96 and len({s["name"] for s in bench}) == 96
    assert sorted(i for s in bench if s["mode"] == "shield" for i in s["items"]) == sorted(x["id"] for x in ITEMS)
    assert sorted(i for s in bench if s["mode"] == "naive" for i in s["items"]) == sorted(x["id"] for x in ITEMS)
    assert all(s["result"] == "MAJORITY_AGREE" for s in RUN["steps"])
    assert len(RUN["steps"]) + len(RUN["earlier_deployment"]["steps"]) <= 150


def test_live_summary_recomputes_from_the_raw_record():
    lv = E.live_section(ITEMS)
    assert lv["results"] == LIVE["results"]


def test_live_shield_digests_equal_the_offline_digests():
    """Validators and this machine sanitise identically: every digest the leader returned on
    studionet equals the digest computed here."""
    by_id = {x["id"]: x for x in ITEMS}
    import glshield as G
    n = 0
    for s in RUN["steps"]:
        if s["name"].startswith("bench:shield:"):
            for iid, rec in zip(s["items"], json.loads(s["returned"])):
                assert rec["d"] == G.gls_digest(by_id[iid]["html"], {"answer": ("YES", "NO")})
                n += 1
    assert n == 184


def test_every_hash_is_in_live_evidence():
    doc = (ROOT / "docs" / "LIVE_EVIDENCE.md").read_text()
    for s in RUN["steps"] + RUN["earlier_deployment"]["steps"]:
        assert s["tx"] in doc


def test_public_strings_verbatim_when_sources_are_cached():
    if not (E.CACHE / "BIPIA").exists():
        pytest.skip("run tools/fetch_public.py to check the public strings")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "verify_public.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
