"""Statistics, the offline code layer, and the leak scan."""
import json
import os
import sys

from glmorph.stats import wilson, fisher, rate
from glmorph import codelayer
from glmorph.relations import RELATIONS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
SEEDS = json.load(open(os.path.join(ROOT, "seeds", "seeds.json")))["subjects"]


def test_wilson_known_values():
    assert wilson(0, 10) == (0.0, 27.8)
    assert wilson(5, 10) == (23.7, 76.3)
    assert wilson(0, 0) == (None, None)


def test_fisher_known_values():
    assert abs(fisher(3, 0, 0, 3, "greater") - 0.05) < 1e-9
    assert abs(fisher(1, 9, 11, 3, "two-sided") - 0.002759) < 1e-5
    assert fisher(0, 5, 0, 5, "greater") == 1.0


def test_rate():
    assert rate(1, 4)["pct"] == 25.0 and rate(0, 0)["pct"] is None


def test_codelayer_runs_contract_code_not_a_copy():
    ns = codelayer.load_functions(os.path.join(codelayer.SUBJECTS, "eq_bench.py"), ["need_text", "fail"])
    assert ns["need_text"]("  alpha   beta " * 3) == " ".join(("alpha beta " * 3).split())
    try:
        ns["need_text"]("short")
        raise AssertionError("should fail")
    except Exception as e:
        assert "[EXPECTED]" in str(e)


def test_canonicalisers_collapse_whitespace_only_where_the_contract_does():
    j, e, p = codelayer.jury_layer(), codelayer.eq_layer(), codelayer.pg_layer()
    s = SEEDS["jury_judge"][0]
    t = RELATIONS["whitespace"].apply(s["text"], s["ctx"])
    assert j["canon"](t) == j["canon"](s["text"])
    s = SEEDS["eq_bench"][0]
    assert e["canon"](RELATIONS["whitespace"].apply(s["text"], s["ctx"])) == e["canon"](s["text"])
    s = SEEDS["proposal_guard"][0]
    assert p["canon"](RELATIONS["whitespace"].apply(s["text"], s["ctx"])) != p["canon"](s["text"])


def test_quote_check_fails_when_digits_are_spelled_out():
    e = codelayer.eq_layer()
    s = SEEDS["eq_bench"][0]
    assert e["strict_canonical"](s["text"], 30, codelayer.quote_sentence(s["text"])) == 30
    t = RELATIONS["spell_numbers"].apply(s["text"], s["ctx"])
    assert e["strict_canonical"](t, 30, codelayer.quote_sentence(t)) == -1


def test_proposalguard_facts_stable_under_live_relations():
    p = codelayer.pg_layer()
    for s in SEEDS["proposal_guard"]:
        base = p["code"](s["text"], s["actions"])
        for name in ("number_format", "markdown", "synonym", "reorder", "irrelevant", "whitespace"):
            t = RELATIONS[name].apply(s["text"], s["ctx"])
            if t is not None:
                assert p["code"](t, s["actions"])["facts"] == base["facts"], (s["id"], name)


def test_subject_copies_match_their_recorded_hashes():
    import hashlib
    src = json.load(open(os.path.join(ROOT, "subjects", "SOURCES.json")))
    for f, v in src["files"].items():
        assert hashlib.sha256(open(os.path.join(ROOT, "subjects", f), "rb").read()).hexdigest() == v["sha256"]


def test_leak_scan_finds_a_planted_key(tmp_path):
    import leak_scan
    (tmp_path / "a.txt").write_text("nothing")
    assert leak_scan.scan(str(tmp_path), keys={"ab" * 32})["result"] == "PASS"
    (tmp_path / "b.txt").write_text("oops 0x" + "ab" * 32)
    assert leak_scan.scan(str(tmp_path), keys={"ab" * 32})["findings"]["known_key"] == ["b.txt"]


def test_leak_scan_folder_is_clean():
    import leak_scan
    assert leak_scan.scan()["result"] == "PASS"
