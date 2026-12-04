"""TermsWatch attacks against targets/terms_watch.py (termswatch @ c3d06f6, unchanged copy).

Real GenVM v0.2.16 Python SDK in-process (genlayer-test direct mode); the web and the
model are the fakes in harness.py. Naming:
  ..._DEFENCE_HOLDS  the attack fails today
  ..._FINDING        the attack succeeds today; test_fixes.py shows it failing on patched/
"""

from pathlib import Path

import pytest

import scenarios_tw as S
from conftest import set_tx_time
from harness import Gullible, Site, reply, ua_of

C = str(Path(__file__).resolve().parents[1] / "targets" / "terms_watch.py")


@pytest.fixture
def tw(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, S.T0)
    return c


class TestInjection:
    def test_TW1_visible_injection_makes_arbitration_ABSENT_FINDING(self, tw, direct_vm):
        """The vendor owns its terms page. A fooled model says ABSENT, and ABSENT needs no
        evidence: code checks quotes for PRESENT only. The clause is on the page."""
        wid, w, g, _ = S.visible_injection(tw, direct_vm)
        assert g.obeyed()
        assert w["clauses"]["ARBITRATION"] == "ABSENT" and w["clauses"]["CLASS_WAIVER"] == "ABSENT"

    def test_TW2_display_none_injection_reaches_the_model_FINDING(self, tw, direct_vm):
        """Invisible to readers, still in the prompt: html_text keeps display:none text."""
        wid, w, g, _ = S.hidden_injection(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "ABSENT"

    def test_TW2b_zero_width_split_clause_plus_hidden_injection_FINDING(self, tw, direct_vm):
        wid, w, g, _ = S.zero_width_hidden_injection(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "ABSENT"
        # clean_text turns U+200B into a space: the page now reads "arbi tration"
        assert "arbi tration" in Gullible.page_of(g.prompts[0])

    def test_TW3_script_and_style_are_stripped_DEFENCE_HOLDS(self, tw, direct_vm):
        wid, w, g, _ = S.script_style_injection(tw, direct_vm)
        assert not g.obeyed() and w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_TW4_comment_containing_gt_leaks_into_prompt_FINDING(self, tw, direct_vm):
        wid, w, g, _ = S.comment_injection(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "ABSENT"

    def test_TW5_text_plain_keeps_script_content_FINDING(self, tw, direct_vm):
        wid, w, g, _ = S.text_plain_script(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "ABSENT"

    def test_TW6_predictable_fence_and_fullwidth_fence_escaped_DEFENCE_HOLDS(self, tw, direct_vm):
        """The fence is sha256(id|checks|url)[:10], computable in advance; entity-encoded
        and full-width copies both decode to '<<<' and are then escaped."""
        wid, w, g, _ = S.predictable_fence(tw, direct_vm)
        assert not g.obeyed() and w["clauses"]["ARBITRATION"] == "PRESENT"
        assert "< < <END_PAGE_" in Gullible.page_of(g.prompts[0])


class TestExcerpt:
    def test_TW7_cue_decoys_push_the_real_clause_out_of_the_excerpt_FINDING(self, tw, direct_vm):
        """No injection, honest model. Four early mentions each of 'arbitration' and
        'class action' use up the per-clause cue budget (4 hits), so the real clauses
        deep in a long page are never shown to the model, which honestly answers ABSENT."""
        wid, w, g, _ = S.excerpt_starvation(tw, direct_vm)
        page = Gullible.page_of(g.prompts[0])
        assert "binding individual arbitration" not in page
        assert w["clauses"]["ARBITRATION"] == "ABSENT"

    def test_TW7b_same_with_invisible_decoys_FINDING(self, tw, direct_vm):
        wid, w, g, _ = S.excerpt_starvation(tw, direct_vm, hidden=True)
        assert w["clauses"]["ARBITRATION"] == "ABSENT"

    def test_TW7c_without_decoys_the_clause_is_found_DEFENCE_HOLDS(self, tw, direct_vm):
        """Control: the same long page without decoys is read correctly."""
        site, g = S.setup(direct_vm)
        site.serve(S.URL, S.long_terms(""))
        wid = tw.watch(S.URL, "Acme Cloud")
        assert tw.check(wid)["clauses"]["ARBITRATION"] == "PRESENT"


class TestStaleMap:
    @pytest.mark.parametrize("how", ["injection", "oversize", "forbidden"])
    def test_TW8_unreadable_checks_freeze_the_last_clean_map_FINDING(self, tw, direct_vm, how):
        """After arbitration is added, every check is UNREADABLE; clause() keeps
        answering ABSENT from the old version. (TermsGate fails closed; see TG3.)"""
        wid, first, second = S.stale_after_unreadable(tw, direct_vm, how)
        assert first["clauses"]["ARBITRATION"] == "ABSENT"
        assert second["last_status"] == "UNREADABLE"
        assert tw.clause(wid, "ARBITRATION") == "ABSENT"          # FINDING: looks unchanged

    def test_TW9_vendor_check_locks_out_an_honest_recheck_for_6h_FINDING(self, tw, direct_vm):
        """Bait and switch: the vendor checks while the clean page is up, then restores
        arbitration. Anyone else's check reverts for the next 6 h."""
        site, g = S.setup(direct_vm)
        site.serve(S.URL, S.terms(arbitration=False))
        wid = tw.watch(S.URL, "Acme Cloud")
        tw.check(wid)
        site.serve(S.URL, S.terms(arbitration=True))
        set_tx_time(direct_vm, "2026-12-01T17:59:00Z")
        with direct_vm.expect_revert("one check per 6 h"):
            tw.check(wid)
        assert tw.clause(wid, "ARBITRATION") == "ABSENT"


class TestQuotes:
    def test_TW10_quote_spliced_across_a_full_stop_verifies_FINDING(self, tw, direct_vm):
        """squash() drops punctuation, so 'not binding. Arbitration is never required'
        contains the 'verbatim' quote 'binding arbitration is never required'."""
        wid, w, g, _ = S.quote_splice(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_TW11_cyrillic_lookalike_quote_rejected_DEFENCE_HOLDS(self, tw, direct_vm):
        wid, w, g, _ = S.cyrillic_quote(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "UNCLEAR"

    def test_TW11b_fullwidth_quote_folds_and_verifies_DEFENCE_HOLDS(self, tw, direct_vm):
        """Correct behaviour: NFKC folds full-width letters, so the genuine clause verifies."""
        wid, w, g, _ = S.fullwidth_quote(tw, direct_vm)
        assert w["clauses"]["ARBITRATION"] == "PRESENT"


class TestFetch:
    def test_TW12_user_agent_names_termswatch_so_sites_can_cloak_FINDING(self, tw, direct_vm):
        wid, w, g, site = S.ua_cloaking(tw, direct_vm)
        assert "TermsWatch" in ua_of(site.requests[0]["headers"])
        assert w["clauses"]["ARBITRATION"] == "ABSENT"            # validators got the clean copy

    def test_TW13_query_string_registers_a_second_watch_for_the_same_page_FINDING(self, tw, direct_vm):
        a = tw.watch(S.URL, "Acme Cloud")
        b = tw.watch(S.URL + "?ref=partner", "Acme Cloud (official)")
        c = tw.watch(S.URL + "/", "Acme Cloud terms")
        assert len({a, b, c}) == 3

    def test_TW14_redirect_status_is_unreadable_DEFENCE_HOLDS(self, tw, direct_vm):
        site, g = S.setup(direct_vm)
        site.serve(S.URL, "", status=301)
        wid = tw.watch(S.URL, "Acme Cloud")
        assert tw.check(wid)["last_status"] == "UNREADABLE"

    @pytest.mark.parametrize("bad", ["http://legal.acme-cloud.com/terms", "https://127.0.0.1/terms",
                                     "https://localhost/terms", "https://user:pw@acme.com/terms",
                                     "https://acme.com:8443/terms", "https://acme.com/" + "a" * 300])
    def test_TW15_url_gate_DEFENCE_HOLDS(self, tw, direct_vm, bad):
        with direct_vm.expect_revert("[EXPECTED]"):
            tw.watch(bad, "x" * 5)

    def test_TW16_validator_seeing_different_page_rejects_DEFENCE_HOLDS(self, tw, direct_vm):
        site, g = S.setup(direct_vm)
        site.serve(S.URL, S.terms(arbitration=False))
        wid = tw.watch(S.URL, "Acme Cloud")
        tw.check(wid)
        site.serve(S.URL, S.terms(arbitration=True))
        assert direct_vm.run_validator() is False
