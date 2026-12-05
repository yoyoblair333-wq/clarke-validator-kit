"""glground.py on its own: normalisation, quote check, checklist validation, recombination, parsing."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import glground as G  # noqa: E402

SRC = ("Either party may terminate this Agreement by giving thirty (30) days’ written notice to the other. "
       "The licence fee is $1,250,000 per year, payable in advance.")
SN = G.gg_norm(SRC)


@pytest.mark.parametrize("q", [
    "by giving thirty (30) days’ written notice",
    "by giving 30 days' written notice",                      # digits for words, straight quote
    "by giving thirty days written notice",                    # words, no duplicate
    "BY   GIVING THIRTY   DAYS’ WRITTEN NOTICE",          # case and whitespace
    "Either party may terminate ... written notice to the other",  # ellipsis fragments in order
    "The licence fee is $1250000 per year",                    # thousands separator dropped
    "fee is $1,250,000 per year, payable",
])
def test_quote_variants_verify(q):
    assert G.gg_quote_ok(q, SN) == (True, "ok")


@pytest.mark.parametrize("q,code", [
    ("by giving sixty days written notice", "not_in_source"),
    ("written notice to the other ... Either party may terminate", "not_in_source"),   # out of order
    ("notice", "too_short"),
    ("", "empty"),
    ("a ... b ... c ... d ... e", "too_many_fragments"),
    ("x" * 900, "too_long"),
])
def test_quote_failures(q, code):
    assert G.gg_quote_ok(q, SN) == (False, code)


def test_glmorph_spelled_out_regression():
    """The kit's EqBench quote_ok required digit strings, so 'thirty days' notice' lost a correct answer.
    Here digits and words are equivalent on both sides."""
    assert G.gg_norm("thirty days") == G.gg_norm("30 days") == G.gg_norm("thirty (30) days")
    assert G.gg_norm("twenty-one") == "21" and G.gg_norm("one hundred and five") == "105"
    assert G.gg_norm("two hundred thousand") == "200000"


def test_partial_word_is_not_a_match():
    assert G.gg_quote_ok("arty may terminate this", SN)[0] is False


CL = {"elements": [{"id": "e1", "text": "first element text"}, {"id": "e2", "text": "second element text"},
                   {"id": "e3", "text": "third element text"}],
      "combine": {"op": "AND", "args": ["e1", {"op": "OR", "args": ["e2", "e3"]}]}, "yes_when": True}


def test_checklist_valid_and_invalid():
    assert G.gg_checklist_check(CL) == []
    assert "combine_ids" in G.gg_checklist_check(dict(CL, combine={"op": "AND", "args": ["e1", "e2"]}))
    assert "bad_combine" in G.gg_checklist_check(dict(CL, combine={"op": "XOR", "args": ["e1", "e2", "e3"]}))
    assert "yes_when" in G.gg_checklist_check(dict(CL, yes_when="yes"))
    dup = dict(CL, elements=CL["elements"][:2] + [{"id": "e1", "text": "again element"}])
    assert "duplicate_id" in G.gg_checklist_check(dup)
    assert G.gg_checklist_check({"elements": []}) == ["keys"]


@pytest.mark.parametrize("vals,exp", [((1, 0, 0), False), ((1, 1, 0), True), ((1, 0, 1), True), ((0, 1, 1), False)])
def test_combine(vals, exp):
    assert G.gg_combine(CL["combine"], dict(zip(("e1", "e2", "e3"), map(bool, vals)))) is exp


def test_yes_when_false_inverts():
    cl = dict(CL, yes_when=False)
    g = {k: {"holds": False} for k in ("e1", "e2", "e3")}
    assert G.gg_answer(cl, g) == {"combined": False, "answer": True}


def test_parse_tolerates_fence_envelope_and_missing():
    reply = "```json\n" + json.dumps({"elements": {"e1": {"verdict": "Holds", "quote": "x"}}}) + "\n```"
    p = G.gg_parse(reply, CL)
    assert p["e1"]["claimed"] == "holds" and p["e2"] == {"claimed": "not_established", "quote": ""}
    with pytest.raises(G.GgReject):
        G.gg_parse("not json", CL)


def test_unquoted_holds_is_demoted():
    cl = {"elements": [{"id": "e1", "text": "termination needs notice"}], "combine": "e1", "yes_when": True}
    r = G.gg_run("q", SRC, cl, {"e1": {"verdict": "holds", "quote": "termination requires ninety days notice"}},
                 {"answer": "yes"})
    assert r["answer"] is False and r["holds_claimed"] == 1 and r["holds_verified"] == 0 and r["mismatch"] is True
    r = G.gg_run("q", SRC, cl, {"e1": {"verdict": "holds", "quote": "giving thirty (30) days’ written notice"}},
                 {"answer": "yes"})
    assert r["answer"] is True and r["mismatch"] is False


def test_parse_error_means_not_established():
    cl = {"elements": [{"id": "e1", "text": "termination needs notice"}], "combine": "e1", "yes_when": True}
    r = G.gg_run("q", SRC, cl, "HOST_ERROR Timeout", "HOST_ERROR Timeout")
    assert r["parse_error"] == "not_json" and r["answer"] is False and r["whole"] is None and r["mismatch"] is False


@pytest.mark.parametrize("w,exp", [({"answer": "yes"}, True), ({"answer": "No"}, False), ('{"answer": "no"}', False),
                                   ("yes.", True), ({"answer": "maybe"}, None), (["yes"], None)])
def test_parse_whole(w, exp):
    assert G.gg_parse_whole(w) is exp


def test_library_has_no_genlayer_import():
    src = open(os.path.join(ROOT, "glground.py"), encoding="utf-8").read()
    assert "import genlayer" not in src and "from genlayer" not in src
