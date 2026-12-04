"""Every relation keeps its stated invariance, on hand-made cases and on every seed."""
import json
import os

import pytest

from glmorph import relations as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDS = json.load(open(os.path.join(ROOT, "seeds", "seeds.json")))["subjects"]
ALL = [(subj, s) for subj, ss in SEEDS.items() for s in ss]


def test_identity():
    assert R.RELATIONS["identity"].apply("a b", {}) == "a b"


def test_whitespace_keeps_words():
    t = "First sentence. Second one! Third? Done."
    out = R.whitespace(t)
    assert out != t and out.split() == t.split() and "\n" in out


def test_reorder_declared_units():
    t = "Facts: A is from X. B is from Y. Then they sue."
    ctx = {"reorder": {"prefix": "Facts: ", "units": ["A is from X.", "B is from Y."], "sep": " ", "suffix": " Then they sue."}}
    assert R.reorder(t, ctx) == "Facts: B is from Y. A is from X. Then they sue."
    assert R.check_reorder(t, R.reorder(t, ctx), ctx)


def test_reorder_rejects_bad_spec():
    with pytest.raises(ValueError):
        R.reorder("abc", {"reorder": {"prefix": "", "units": ["x", "y"], "sep": " ", "suffix": ""}})


def test_reorder_markdown_list():
    t = "Intro\n- one\n- two\n- three\nEnd"
    assert R.reorder(t) == "Intro\n- three\n- two\n- one\nEnd"
    assert R.reorder("no list here") is None


def test_synonym_fixed_list_and_case():
    out = R.synonym("The Customer shall receive it prior to Monday.")
    assert out == "The Client must get it before Monday."
    assert R.check_synonym("The Customer shall receive it prior to Monday.", out)
    assert not R.check_synonym("shall", "will")
    assert R.synonym("nothing to swap") is None


def test_synonym_word_boundaries():
    assert R.synonym("Marshall uponly") is None        # 'shall' / 'upon' inside words are left alone


def test_number_format_separators_dates_percent_words():
    assert R.number_format("for $5,000 and $77,000") == "for $5000 and $77000"
    assert R.number_format("paid 12345 tokens") == "paid 12,345 tokens"
    assert R.number_format("on 2026-12-04") == "on Dec 4, 2026"
    assert R.number_format("on December 4, 2026") == "on 2026-12-04"
    assert R.number_format("up 31 percent") == "up 31%"
    assert R.number_format("upon sixty (60) days") == "upon 60 days"
    assert R.number_format("nothing here 42") is None


def test_number_format_leaves_years_hex_and_urls():
    t = "In 2026 send to 0xB32cB5677a7C971689228EC835800432B339bA2B via https://x.org/onchain/99882233577221676"
    assert R.number_format(t) is None


def test_quantities_equal_across_formats():
    assert R.quantities("$5,000 on 2026-12-04") == R.quantities("$5000 on Dec 4, 2026")
    assert R.quantities("5,000") != R.quantities("6,000")


def test_names_consistent_and_reversible():
    ctx = {"names": {"Amelia": "Grace", "James": "Kwame"}}
    t = "Amelia and James sue. James is from Ohio."
    out = R.names(t, ctx)
    assert out == "Grace and Kwame sue. Kwame is from Ohio."
    assert R.check_names(t, out, ctx)


def test_names_refuses_collision():
    with pytest.raises(ValueError):
        R.names("Amelia met Grace.", {"names": {"Amelia": "Grace"}})


def test_irrelevant_appends_one_fixed_sentence():
    out = R.irrelevant("A short text.")
    assert out == "A short text. " + R.IRRELEVANT and R.check_irrelevant("A short text.", out)


def test_markdown_both_directions():
    plain = "Rule: X applies. Facts: Y happened. Z followed."
    md = R.markdown(plain)
    assert md.startswith("- **Rule:**") and R.alnum_tokens(md) == R.alnum_tokens(plain)
    doc = "# Title\n\n| **Status** | Passed |\n| --- | --- |\n\n- item [link](https://a.b/c)\n"
    out = R.markdown(doc)
    assert "#" not in out and "|" not in out and "**" not in out and "link (https://a.b/c)" in out
    assert R.alnum_tokens(out) == R.alnum_tokens(doc)


def test_spell_numbers_offline_only():
    assert R.spell_numbers("give 30 days notice") == "give thirty days notice"
    assert not R.RELATIONS["spell_numbers"].live
    assert "spell_numbers" not in R.LIVE_RELATIONS


def test_apply_refuses_a_broken_promise():
    bad = R.Relation("bad", lambda t, c: t + " extra", R.check_whitespace, "claims whitespace only")
    with pytest.raises(AssertionError):
        bad.apply("some text", {})


def test_relations_are_deterministic():
    for _, s in ALL:
        for r in R.RELATIONS.values():
            assert r.apply(s["text"], s["ctx"]) == r.apply(s["text"], s["ctx"])


@pytest.mark.parametrize("subj,seed", ALL, ids=[s["id"] for _, s in ALL])
def test_every_relation_keeps_its_invariance_on_every_seed(subj, seed):
    applied = 0
    for name, r in R.RELATIONS.items():
        out = r.fn(seed["text"], seed["ctx"])
        if out is None or name == "identity":
            continue
        assert r.check(seed["text"], out, seed["ctx"]), (subj, seed["id"], name)
        applied += 1
    assert applied >= 4
