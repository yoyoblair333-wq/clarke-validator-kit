"""The question set: provenance, classes, and no answer leakage into the evidence."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QS = json.loads((ROOT / "data" / "questions.json").read_text())


def test_dataset_rebuilds_byte_for_byte(tmp_path):
    before = (ROOT / "data" / "questions.json").read_bytes()
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_dataset.py")], check=True, capture_output=True)
    assert (ROOT / "data" / "questions.json").read_bytes() == before


def test_ids_unique_and_classes_known():
    ids = [q["qid"] for q in QS]
    assert len(ids) == len(set(ids)) == 44
    assert {q["cls"] for q in QS} == {"disputed", "contested_reporting", "clean", "control_unrelated", "control_stale"}


def test_market_items_have_official_answer_and_source():
    for q in QS:
        if q["cls"].startswith("control"):
            assert q["official"] is None and q["expected"] == "UNKNOWN" and q["control_of"]
            continue
        assert q["official"] in ("YES", "NO") and q["expected"] == q["official"]
        assert q["source"].startswith("https://gamma-api.polymarket.com/markets?slug=" + q["slug"])


def test_disputed_class_means_a_recorded_uma_dispute():
    for q in QS:
        if q["cls"] == "disputed":
            assert q["uma_statuses"].count("disputed") >= 1 and q["disputes"] >= 1
        if q["cls"] == "clean" and q["uma_statuses"]:
            assert "disputed" not in q["uma_statuses"]


def test_disputed_items_carry_the_markets_own_rules():
    for q in QS:
        if q["cls"] in ("disputed", "contested_reporting"):
            assert q["rules_src"] == "api", q["qid"]


def test_evidence_is_wikipedia_and_never_the_market_itself():
    for q in QS:
        assert 1 <= len(q["evidence"]) <= 2
        for u in q["evidence"]:
            assert u.startswith("https://en.wikipedia.org/w/api.php?")
            assert "polymarket" not in u.lower() and "uma" not in u.lower().split("?")[1].split("&gsrsearch")[0]


def test_question_and_rules_fit_the_contract_guards():
    for q in QS:
        assert 10 <= len(q["question"]) <= 300 and len(q["rules"]) <= 900 and len(q["deadline"]) <= 60
