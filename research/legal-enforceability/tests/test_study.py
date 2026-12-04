"""Offline checks for the legal-enforceability study: data files agree with each other and with the
README, the census patterns behave as documented, and the summary PDF is one page."""
import csv
import json
import os
import re
import sys

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import census  # noqa: E402

README = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
REQ = json.load(open(os.path.join(ROOT, "data", "requirements.json")))
SRC = json.load(open(os.path.join(ROOT, "data", "sources.json")))
SUMM = json.load(open(os.path.join(ROOT, "data", "census_summary.json")))
FEATS = {r["feature"]: r for r in csv.DictReader(open(os.path.join(ROOT, "data", "census_features.csv")))}


def test_requirement_statuses_are_valid_and_counted_in_readme():
    legend = set(REQ["status_legend"])
    rows = REQ["rows"]
    assert len(rows) == 15
    for r in rows:
        assert r["stock"] in legend and r["with_checklist"] in legend
    stock_partly = sum(r["stock"] == "PARTLY" for r in rows)
    stock_met = sum(r["stock"] == "MET" for r in rows)
    full = sum(r["with_checklist"] in ("MET", "DESIGN") for r in rows)
    part = sum(r["with_checklist"] == "PARTLY" for r in rows)
    assert f"**{stock_met}** fully; {stock_partly} in part" in README
    assert f"**15** ({full} fully, {part} in part)" in README


def test_readme_table_matches_matrix():
    words = {"MET": "MET", "DESIGN": "DESIGN", "PARTLY": "PARTLY", "MISSED": "MISSED", "OPEN": "OPEN"}
    lines = [l for l in README.splitlines() if re.match(r"\| \d+ \| ", l)]
    assert len(lines) == len(REQ["rows"])
    for line, r in zip(lines, REQ["rows"]):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells[3] == words[r["stock"]], line[:60]
        assert cells[4].startswith(words[r["with_checklist"]]), line[:60]


def test_every_readme_link_to_a_source_is_registered():
    urls = {s["url"] for s in SRC["sources"]} | {s.get("official_url") for s in SRC["sources"]}
    ext = re.findall(r"\]\((https?://[^)\s]+)\)", README)
    legal = [u for u in ext if "github" not in u and "genlayer.com" not in u and "yoyoblair333" not in u]
    sec = README[README.index("## Sources"):]
    for u in re.findall(r"\]\((https?://[^)\s]+)\)", sec):
        if "legislation.gov.uk/ukpga/1996/23/section" in u or "law.cornell.edu" in u or "public.law" in u:
            continue  # individual sections of a registered act
        assert u in urls or "docs.genlayer.com" in u, u
    assert legal


def test_every_source_was_opened_or_flagged():
    for s in SRC["sources"]:
        assert s["opened"] is True
        if s["host"].startswith("secondary"):
            assert "NOT VERIFIED" in s["caveat"]
    assert "**Not verified**" in README


def test_census_numbers_in_readme():
    assert f"**{SUMM['cohort_sources']:,}**" in README
    assert f"{SUMM['corpus_sources']:,}" in README
    assert f"**{SUMM['all_four_core_features']}**, from {SUMM['all_four_core_features_deployers']} deployers" in README
    for fid, r in FEATS.items():
        pct = f"{100 * int(r['sources']) / SUMM['cohort_sources']:.1f}%"
        assert pct in README, (fid, pct)


def test_published_data_has_no_addresses_or_source_text():
    for name in ("census_summary.json", "census_features.csv", "census_handcheck.json"):
        text = open(os.path.join(ROOT, "data", name)).read()
        assert not re.search(r"0x[0-9a-fA-F]{40}", text), name
        assert "def " not in text and "gl.Contract" not in text, name


def test_strip_comments_drops_comments_and_docstrings_but_keeps_prompts():
    src = 'def f():\n    """dispute docstring"""\n    # dispute comment\n    p = "decide the dispute"\n    return p\n'
    out = census.strip_comments(src)
    assert "docstring" not in out and "comment" not in out and "decide the dispute" in out


def test_method_features_use_public_write_names_only():
    code = ("class C(gl.Contract):\n    @gl.public.write\n    def appeal(self):\n        pass\n"
            "    def _human_override(self):\n        pass\n")
    f = census.features_of(code)
    assert f["appeal"] == "appeal" and f["human"] is None


def test_example_contract_has_all_eight_features():
    code = census.strip_comments(open(os.path.join(ROOT, "example", "enforceable_verdict.py")).read())
    assert census.in_cohort(code)
    f = census.features_of(code)
    assert all(f.values()), f


def test_summary_pdf_is_one_page():
    pypdf = pytest.importorskip("pypdf")
    assert len(pypdf.PdfReader(os.path.join(ROOT, "summary.pdf")).pages) == 1


def test_disclaimer_and_clause_labels():
    assert README.startswith("# Can a GenLayer verdict hold up in court?")
    assert "educational research, not legal advice" in README.lower()
    clause = open(os.path.join(ROOT, "clause", "model_clause.md")).read()
    assert "ILLUSTRATIVE TEMPLATE. NOT LEGAL ADVICE." in clause
