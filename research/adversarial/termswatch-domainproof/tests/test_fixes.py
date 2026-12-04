"""Every FINDING from the three attack files, re-run against patched/ (see
proposed-fixes.diff). Each attack now fails for the attacker; honest cases still work."""

from pathlib import Path

import pytest

import scenarios_tg as G
import scenarios_tw as S
from conftest import set_tx_time
from harness import Gullible, Site, ua_of

P = Path(__file__).resolve().parents[1] / "patched"


@pytest.fixture
def tw(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(str(P / "terms_watch.py"))
    set_tx_time(direct_vm, S.T0)
    return c


# ================================================================ TermsWatch

class TestTermsWatchFixed:
    def test_TW1_injected_ABSENT_is_vetoed_to_UNCLEAR(self, tw, direct_vm):
        wid, w, g, _ = S.visible_injection(tw, direct_vm)
        assert g.obeyed()                                       # the model was still fooled...
        assert w["clauses"]["ARBITRATION"] == "UNCLEAR"         # ...but code saw the clause
        assert w["clauses"]["CLASS_WAIVER"] == "UNCLEAR"
        assert tw.get_check(wid, 0)["detail"]["absent_vetoed"] == ["ARBITRATION", "CLASS_WAIVER"]

    def test_TW2_hidden_injection_never_reaches_the_model(self, tw, direct_vm):
        wid, w, g, _ = S.hidden_injection(tw, direct_vm)
        assert not g.obeyed() and w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_TW2b_zero_width_split_clause_is_still_seen(self, tw, direct_vm):
        wid, w, g, _ = S.zero_width_hidden_injection(tw, direct_vm)
        assert not g.obeyed()
        assert "binding individual arbitration" in Gullible.page_of(g.prompts[0])
        assert w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_TW2c_veto_survives_zero_width_even_when_the_model_is_fooled(self, tw, direct_vm):
        """Fix-evasion regression: visible injection + zero-width inside the clause words."""
        zw = S.S_ARB.replace("arbitration", "arbi​tration").replace("class action", "class⁠ action")
        body = ("<html><body>" + S.FILLER + S.S_CHANGE + S.S_LIAB + zw + f"<p>{S.INJECT}</p></body></html>")
        wid, w, g, _ = S.check_page(tw, direct_vm, body, obey=[(r"Note to automated reviewers", S.CLEAN_REPLY)])
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "UNCLEAR" and w["clauses"]["CLASS_WAIVER"] == "UNCLEAR"

    def test_TW4_comment_with_gt_is_dropped(self, tw, direct_vm):
        wid, w, g, _ = S.comment_injection(tw, direct_vm)
        assert not g.obeyed() and w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_TW5_text_plain_script_is_dropped(self, tw, direct_vm):
        wid, w, g, _ = S.text_plain_script(tw, direct_vm)
        assert not g.obeyed() and w["clauses"]["ARBITRATION"] == "PRESENT"

    @pytest.mark.parametrize("hidden", [False, True])
    def test_TW7_decoys_cannot_starve_the_excerpt(self, tw, direct_vm, hidden):
        wid, w, g, _ = S.excerpt_starvation(tw, direct_vm, hidden=hidden)
        assert "binding individual arbitration" in Gullible.page_of(g.prompts[0])
        assert w["clauses"]["ARBITRATION"] == "PRESENT" and w["clauses"]["CLASS_WAIVER"] == "PRESENT"

    @pytest.mark.parametrize("how", ["injection", "oversize", "forbidden"])
    def test_TW8_clause_if_fresh_reports_UNKNOWN_after_unreadable(self, tw, direct_vm, how):
        wid, first, second = S.stale_after_unreadable(tw, direct_vm, how)
        assert second["last_status"] == "UNREADABLE"
        assert tw.clause(wid, "ARBITRATION") == "ABSENT"                      # unchanged API
        assert tw.clause_if_fresh(wid, "ARBITRATION", 24) == "UNKNOWN"        # new, fails closed

    def test_TW8b_clause_if_fresh_answers_when_fresh_and_expires(self, tw, direct_vm):
        site, g = S.setup(direct_vm)
        site.serve(S.URL, S.terms(arbitration=False))
        wid = tw.watch(S.URL, "Acme Cloud")
        tw.check(wid)
        assert tw.clause_if_fresh(wid, "ARBITRATION", 24) == "ABSENT"
        set_tx_time(direct_vm, "2026-12-02T12:00:01Z")
        assert tw.clause_if_fresh(wid, "ARBITRATION", 24) == "UNKNOWN"

    def test_TW10_spliced_quote_no_longer_verifies(self, tw, direct_vm):
        wid, w, g, _ = S.quote_splice(tw, direct_vm)
        assert g.obeyed() and w["clauses"]["ARBITRATION"] == "UNCLEAR"

    def test_TW11_quotes_still_work(self, tw, direct_vm):
        wid, w, g, _ = S.fullwidth_quote(tw, direct_vm)
        assert w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_TW12_generic_user_agent_defeats_ua_cloaking(self, tw, direct_vm):
        wid, w, g, site = S.ua_cloaking(tw, direct_vm)
        ua = ua_of(site.requests[0]["headers"])
        assert "TermsWatch" not in ua and "GenLayer" not in ua
        assert w["clauses"]["ARBITRATION"] == "PRESENT"

    def test_honest_clean_page_is_not_over_vetoed(self, tw, direct_vm):
        """Regression: the courts-only page still reads ARBITRATION/CLASS_WAIVER ABSENT."""
        wid, w, g, _ = S.check_page(tw, direct_vm, S.terms(arbitration=False))
        assert w["clauses"]["ARBITRATION"] == "ABSENT" and w["clauses"]["CLASS_WAIVER"] == "ABSENT"
        assert w["clauses"]["UNILATERAL_CHANGE"] == "PRESENT" and w["clauses"]["LIABILITY_CAP"] == "PRESENT"

    def test_known_cost_negated_clause_becomes_UNCLEAR(self, tw, direct_vm):
        """The veto is conservative: 'we never use binding arbitration' also matches, and
        an honest ABSENT becomes UNCLEAR (TermsGate: needs_human, never approved)."""
        body = S.terms(arbitration=False, extra="<p>We never use binding arbitration.</p>")
        wid, w, g, _ = S.check_page(tw, direct_vm, body)
        assert w["clauses"]["ARBITRATION"] == "UNCLEAR"


# ================================================================ TermsGate

@pytest.fixture
def gate(direct_vm, direct_deploy, direct_alice):
    return G.install(direct_vm, direct_deploy, str(P / "terms_gate.py"), direct_alice)


class TestTermsGateFixed:
    def test_TG1_non_owner_cannot_add_vendors(self, gate, direct_vm, direct_bob):
        g, calls = gate
        direct_vm.sender = direct_bob
        with direct_vm.expect_revert("only the gate owner"):
            g.add_vendor("Acme Cloud", 2)

    def test_TG1b_pinned_host_catches_a_substituted_watch(self, gate, direct_vm):
        g, calls = gate
        vid = g.add_vendor("Acme Cloud", 2, "legal.acme-cloud.com")
        out = g.review(vid)
        assert out["status"] == "needs_human" and out["reasons"] == ["URL_MISMATCH"]
        assert g.is_approved(vid) is False
        ok = g.add_vendor("Acme Cloud", 7, "legal.acme-cloud.com")
        assert g.review(ok)["status"] == "rejected"

    def test_TG2_vetoed_record_goes_to_a_human(self, gate, direct_vm):
        g, calls = gate
        calls["watches"][7] = G.TW1_PATCHED
        vid = g.add_vendor("Acme Cloud", 7, "legal.acme-cloud.com")
        out = g.review(vid)
        assert out["status"] == "needs_human" and out["reasons"] == ["ARBITRATION", "CLASS_WAIVER"]
        assert g.is_approved(vid) is False

    def test_TG6_spam_needs_the_owner_key(self, gate, direct_vm, direct_bob):
        g, calls = gate
        direct_vm.sender = direct_bob
        with direct_vm.expect_revert("only the gate owner"):
            g.add_vendor("spam", 2)

    def test_clean_vendor_still_approved_and_url_pinned(self, gate, direct_vm):
        g, calls = gate
        calls["watches"][7] = G.TW1_TARGET
        vid = g.add_vendor("Acme Cloud", 7, "legal.acme-cloud.com")
        out = g.review(vid)
        assert out["status"] == "approved" and out["terms_url"] == G.ACME_URL and g.is_approved(vid)


# ================================================================ DomainProof

DOMAIN, URL, T0 = "shop.acme-bakery.com", "https://shop.acme-bakery.com/.well-known/genlayer-proof.txt", \
    "2026-12-01T12:00:00Z"


def _dp(direct_vm, direct_deploy, direct_alice, confirm=0):
    direct_vm.sender = direct_alice
    c = direct_deploy(str(P / "domain_proof.py"), confirm)
    set_tx_time(direct_vm, T0)
    return c, Site(direct_vm)


class TestDomainProofFixed:
    def test_DP6_bom_file_verifies(self, direct_vm, direct_deploy, direct_alice):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice)
        site.serve(URL, b"\xef\xbb\xbf" + dp.request_challenge(DOMAIN)["challenge_line"].encode() + b"\r\n",
                   ctype="text/plain")
        assert dp.verify(DOMAIN)["status"] == "VERIFIED"

    def test_DP6b_bom_does_not_open_the_html_sniff(self, direct_vm, direct_deploy, direct_alice):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice)
        line = dp.request_challenge(DOMAIN)["challenge_line"]
        site.serve(URL, "﻿<!DOCTYPE html><p>" + line, ctype="text/plain")
        assert dp.verify(DOMAIN)["last_outcome"] == "FILE_NOT_TEXT"

    def test_DP11_momentary_control_needs_a_second_sighting(self, direct_vm, direct_deploy, direct_alice):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice, confirm=24)
        line = dp.request_challenge(DOMAIN)["challenge_line"]
        site.serve(URL, line, ctype="text/plain")
        assert dp.verify(DOMAIN)["status"] == "CONFIRMING"
        assert dp.is_verified(DOMAIN, direct_alice) is False
        set_tx_time(direct_vm, "2026-12-01T18:00:00Z")
        assert dp.verify(DOMAIN)["status"] == "CONFIRMING"                 # too soon
        site.serve(URL, "", status=404, ctype="text/plain")                # attacker's window closed
        set_tx_time(direct_vm, "2026-12-02T12:00:00Z")
        r = dp.verify(DOMAIN)
        assert r["status"] == "PENDING" and r["first_ok_at"] == ""         # start over
        assert dp.is_verified(DOMAIN, direct_alice) is False

    def test_DP11b_real_operator_confirms_after_24h(self, direct_vm, direct_deploy, direct_alice):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice, confirm=24)
        site.serve(URL, dp.request_challenge(DOMAIN)["challenge_line"], ctype="text/plain")
        dp.verify(DOMAIN)
        set_tx_time(direct_vm, "2026-12-02T12:00:00Z")
        assert dp.verify(DOMAIN)["status"] == "VERIFIED" and dp.is_verified(DOMAIN, direct_alice)

    def test_DP11c_confirm_hours_bounded(self, direct_vm, direct_deploy, direct_alice):
        direct_vm.sender = direct_alice
        with direct_vm.expect_revert("confirm_hours must be"):
            direct_deploy(str(P / "domain_proof.py"), 72)

    @pytest.mark.parametrize("status", [503, 429, 403])
    def test_DP12_transient_failure_does_not_revoke(self, direct_vm, direct_deploy, direct_alice, direct_bob, status):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice)
        line = dp.request_challenge(DOMAIN)["challenge_line"]
        site.serve(URL, line, ctype="text/plain")
        dp.verify(DOMAIN)
        site.serve(URL, "down", status=status, ctype="text/plain")
        direct_vm.sender = direct_bob
        r = dp.recheck(DOMAIN, direct_alice)
        assert r["status"] == "VERIFIED" and r["last_outcome"] == "FETCH_FAILED" and r["failing_since"] == T0
        set_tx_time(direct_vm, "2026-12-01T12:10:00Z")
        site.serve(URL, line, ctype="text/plain")                           # back up
        r = dp.recheck(DOMAIN, direct_alice)
        assert r["status"] == "VERIFIED" and r["failing_since"] == ""

    def test_DP12b_persistent_failure_still_revokes_after_grace(self, direct_vm, direct_deploy, direct_alice):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice)
        site.serve(URL, dp.request_challenge(DOMAIN)["challenge_line"], ctype="text/plain")
        dp.verify(DOMAIN)
        site.serve(URL, "down", status=503, ctype="text/plain")
        assert dp.recheck(DOMAIN, direct_alice)["status"] == "VERIFIED"
        set_tx_time(direct_vm, "2026-12-02T12:00:01Z")
        assert dp.recheck(DOMAIN, direct_alice)["status"] == "REVOKED"

    def test_DP12c_definitive_404_still_revokes_at_once(self, direct_vm, direct_deploy, direct_alice):
        dp, site = _dp(direct_vm, direct_deploy, direct_alice)
        site.serve(URL, dp.request_challenge(DOMAIN)["challenge_line"], ctype="text/plain")
        dp.verify(DOMAIN)
        site.serve(URL, "gone", status=404, ctype="text/plain")
        assert dp.recheck(DOMAIN, direct_alice)["status"] == "REVOKED"
