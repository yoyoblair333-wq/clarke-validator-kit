"""DomainProof attacks against targets/domain_proof.py (domainproof @ 4a132ba, unchanged copy).

DomainProof asks no model, so the gullible model is not used here; the fake web
(harness.Site) serves the proof file and records every request.
"""

from pathlib import Path

import pytest

from conftest import set_tx_time
from harness import Site

C = str(Path(__file__).resolve().parents[1] / "targets" / "domain_proof.py")
DOMAIN = "shop.acme-bakery.com"
URL = f"https://{DOMAIN}/.well-known/genlayer-proof.txt"
T0 = "2026-12-01T12:00:00Z"


@pytest.fixture
def dp(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, T0)
    return c


@pytest.fixture
def site(direct_vm):
    return Site(direct_vm)


def line_for(dp, domain=DOMAIN):
    return dp.request_challenge(domain)["challenge_line"]


# ---------------------------------------------------------------- replay / binding

def test_DP1_alices_line_never_verifies_bob_DEFENCE_HOLDS(dp, direct_vm, site, direct_alice, direct_bob):
    a = line_for(dp)
    site.serve(URL, a + "\n", ctype="text/plain")
    direct_vm.sender = direct_bob
    dp.request_challenge(DOMAIN)
    assert dp.verify(DOMAIN)["last_outcome"] == "LINE_MISSING"


def test_DP2_old_line_dies_on_rechallenge_DEFENCE_HOLDS(dp, direct_vm, site):
    old = line_for(dp)
    set_tx_time(direct_vm, "2026-12-01T12:05:00Z")
    new = line_for(dp)
    assert new != old
    site.serve(URL, old, ctype="text/plain")
    assert dp.verify(DOMAIN)["last_outcome"] == "LINE_MISSING"


def test_DP3_parent_and_www_are_different_sites_DEFENCE_HOLDS(dp, direct_vm, site):
    line = line_for(dp, "www.acme-bakery.com")
    site.serve("https://acme-bakery.com/.well-known/genlayer-proof.txt", line, ctype="text/plain")
    dp.request_challenge("acme-bakery.com")
    assert dp.verify("acme-bakery.com")["last_outcome"] == "LINE_MISSING"


# ---------------------------------------------------------------- unicode / whitespace

@pytest.mark.parametrize("mutate", [
    lambda s: s.replace("a", "а", 1),                     # Cyrillic а
    lambda s: s.replace("domain=", "domain=​"),      # zero-width space
    lambda s: s.replace(" ", " ", 1),                # no-break space inside the line
    lambda s: s.translate({ord(c): ord(c) + 0xFEE0 for c in "0123456789"}),   # full-width digits
])
def test_DP4_lookalike_or_invisible_characters_never_verify_DEFENCE_HOLDS(dp, direct_vm, site, mutate):
    site.serve(URL, mutate(line_for(dp)), ctype="text/plain")
    assert dp.verify(DOMAIN)["status"] == "PENDING"


def test_DP5_surrounding_whitespace_and_crlf_forgiven_DEFENCE_HOLDS(dp, direct_vm, site):
    site.serve(URL, "# proofs\r\n   " + line_for(dp) + "  \t\r\n", ctype="text/plain")
    assert dp.verify(DOMAIN)["status"] == "VERIFIED"


def test_DP6_utf8_bom_makes_a_correct_file_fail_FINDING(dp, direct_vm, site):
    """Windows Notepad saves UTF-8 with a byte-order mark. The decoded first line starts
    with U+FEFF, which str.strip() keeps, so the genuine operator is told LINE_MISSING."""
    site.serve(URL, b"\xef\xbb\xbf" + line_for(dp).encode() + b"\r\n", ctype="text/plain")
    assert dp.verify(DOMAIN)["last_outcome"] == "LINE_MISSING"


# ---------------------------------------------------------------- content type / size / redirects

@pytest.mark.parametrize("ctype,prefix", [("text/html", ""), ("application/json", ""),
                                          ("text/plain", "<!DOCTYPE html><p>"), ("text/plain", "<html><p>")])
def test_DP7_catch_all_pages_rejected_DEFENCE_HOLDS(dp, direct_vm, site, ctype, prefix):
    site.serve(URL, prefix + line_for(dp), ctype=ctype)
    assert dp.verify(DOMAIN)["last_outcome"] == "FILE_NOT_TEXT"


def test_DP8_oversize_file_rejected_DEFENCE_HOLDS(dp, direct_vm, site):
    site.serve(URL, line_for(dp) + "\n" + "#" * 8_200, ctype="text/plain")
    assert dp.verify(DOMAIN)["last_outcome"] == "FILE_TOO_BIG"


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_DP9_redirect_status_is_not_a_proof_DEFENCE_HOLDS(dp, direct_vm, site, status):
    """If the host hands the contract a 3xx it is FILE_NOT_FOUND. Whether GenVM follows
    redirects before the contract sees them is a host property; see README (live probe)."""
    line = line_for(dp)
    site.serve(URL, line, status=status, ctype="text/plain")
    assert dp.verify(DOMAIN)["last_outcome"] == "FILE_NOT_FOUND"


@pytest.mark.parametrize("bad", ["https://acme.com", "acme.com/x", "acme.com:443", "127.0.0.1", "intranet",
                                 "box.internal", "shop.local", "xn--80ak6aa92e.com" + "a" * 250, "аcme.com"])
def test_DP10_domain_gate_DEFENCE_HOLDS(dp, direct_vm, bad):
    with direct_vm.expect_revert("[EXPECTED]"):
        dp.request_challenge(bad)


# ---------------------------------------------------------------- timing / race / griefing

def test_DP11_momentary_control_buys_a_90_day_proof_FINDING(dp, direct_vm, site, direct_alice):
    """Anyone who can place a file for one fetch (a takeover window, a compromised CMS,
    a shared host) gets a 90-day proof. Removing the file changes nothing until
    someone happens to call recheck()."""
    site.serve(URL, line_for(dp), ctype="text/plain")
    assert dp.verify(DOMAIN)["status"] == "VERIFIED"
    site.serve(URL, "", status=404, ctype="text/plain")              # gone a minute later
    set_tx_time(direct_vm, "2027-02-28T12:00:00Z")                   # 89 days on
    assert dp.is_verified(DOMAIN, direct_alice) is True              # FINDING


@pytest.mark.parametrize("status", [503, 429, 403])
def test_DP12_one_failed_fetch_lets_anyone_revoke_FINDING(dp, direct_vm, site, direct_alice, direct_bob, status):
    """Anyone may recheck() at any time. During a 5-minute outage, a rate limit or a
    bot wall (503/429/403) the proof is REVOKED, and the operator must request a NEW
    challenge and republish a new line: the old nonce is dead."""
    line = line_for(dp)
    site.serve(URL, line, ctype="text/plain")
    dp.verify(DOMAIN)
    site.serve(URL, "Service Unavailable", status=status, ctype="text/plain")
    direct_vm.sender = direct_bob
    r = dp.recheck(DOMAIN, direct_alice)
    assert r["status"] == "REVOKED" and r["last_outcome"] == "FILE_NOT_FOUND"
    site.serve(URL, line, ctype="text/plain")                         # site back up
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("request a new challenge first"):
        dp.verify(DOMAIN)


def test_DP13_removed_line_revoked_by_a_stranger_DEFENCE_HOLDS(dp, direct_vm, site, direct_alice, direct_bob):
    """Domain sold: the line is gone (404). A stranger's recheck revokes at once."""
    site.serve(URL, line_for(dp), ctype="text/plain")
    dp.verify(DOMAIN)
    site.serve(URL, "not found", status=404, ctype="text/plain")
    direct_vm.sender = direct_bob
    assert dp.recheck(DOMAIN, direct_alice)["status"] == "REVOKED"
    assert dp.is_verified(DOMAIN, direct_alice) is False


def test_DP14_race_two_claimants_only_the_published_address_wins_DEFENCE_HOLDS(dp, direct_vm, site,
                                                                              direct_alice, direct_bob):
    a = line_for(dp)
    direct_vm.sender = direct_bob
    dp.request_challenge(DOMAIN)
    site.serve(URL, a, ctype="text/plain")
    assert dp.verify(DOMAIN)["status"] == "PENDING"                 # bob verifies first, fails
    direct_vm.sender = direct_alice
    assert dp.verify(DOMAIN)["status"] == "VERIFIED"


def test_DP15_sixteen_pending_squatters_do_not_block_the_operator_DEFENCE_HOLDS(dp, direct_vm, site):
    from eth_account import Account
    for i in range(16):
        direct_vm.sender = bytes.fromhex(Account.create().address[2:])
        dp.request_challenge(DOMAIN)
    direct_vm.sender = bytes.fromhex(Account.create().address[2:])
    site.serve(URL, line_for(dp), ctype="text/plain")
    assert dp.verify(DOMAIN)["status"] == "VERIFIED"


def test_DP16_expired_challenge_cannot_be_verified_DEFENCE_HOLDS(dp, direct_vm, site):
    site.serve(URL, line_for(dp), ctype="text/plain")
    set_tx_time(direct_vm, "2026-12-04T12:00:01Z")                   # 72 h + 1 s
    assert dp.verify(DOMAIN)["status"] == "FAILED"


def test_DP17_validator_seeing_a_different_file_rejects_DEFENCE_HOLDS(dp, direct_vm, site):
    line = line_for(dp)
    site.serve(URL, line, ctype="text/plain")
    dp.verify(DOMAIN)
    site.serve(URL, "nothing here", ctype="text/plain")
    assert direct_vm.run_validator() is False


def test_DP18_user_agent_is_identifiable(dp, direct_vm, site):
    """Recorded for the threat model: the fetch announces itself, so a site can serve the
    proof file to validators only. That is the operator proving control, so no finding."""
    site.serve(URL, line_for(dp), ctype="text/plain")
    dp.verify(DOMAIN)
    from harness import ua_of
    assert "GenLayer-DomainProof" in ua_of(site.requests[0]["headers"])
