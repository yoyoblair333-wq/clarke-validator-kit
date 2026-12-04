"""TermsGate attacks against targets/terms_gate.py (termswatch @ c3d06f6, unchanged copy)."""

from pathlib import Path

import pytest

import scenarios_tg as S
from conftest import set_tx_time

C = str(Path(__file__).resolve().parents[1] / "targets" / "terms_gate.py")


@pytest.fixture
def gate(direct_vm, direct_deploy, direct_alice):
    return S.install(direct_vm, direct_deploy, C, direct_alice)


def test_TG1_anyone_lists_a_vendor_against_someone_elses_clean_terms_FINDING(gate, direct_vm, direct_bob):
    """Acme's real terms (watch 7) carry arbitration. Bob, not the gate owner, adds
    "Acme Cloud" pointing at an unrelated clean page (watch 2). Nothing ties a vendor
    to its own terms page, and add_vendor has no access control."""
    g, calls = gate
    direct_vm.sender = direct_bob
    vid = g.add_vendor("Acme Cloud", 2)
    assert g.review(vid)["status"] == "approved"
    assert g.is_approved(vid) is True                       # FINDING
    real = g.add_vendor("Acme Cloud", 7)
    assert g.review(real)["status"] == "rejected"           # the honest listing is rejected


def test_TG2_injection_result_flows_through_to_approval_FINDING(gate, direct_vm):
    """TW1's record (arbitration hidden from the model by injection) is approved."""
    g, calls = gate
    calls["watches"][7] = S.TW1_TARGET
    vid = g.add_vendor("Acme Cloud", 7)
    assert g.review(vid)["status"] == "approved" and g.is_approved(vid) is True


def test_TG3_unreadable_latest_check_fails_closed_DEFENCE_HOLDS(gate, direct_vm):
    """TW8 (stale map) does NOT get through the gate: it reads last_status."""
    g, calls = gate
    calls["watches"][7] = S.TW1_TARGET
    vid = g.add_vendor("Acme Cloud", 7)
    g.review(vid)
    calls["watches"][7] = dict(S.TW1_TARGET, last_status="UNREADABLE", last_check="2026-12-01T19:30:00Z")
    assert g.is_approved(vid) is False
    assert g.review(vid)["status"] == "unverified"


def test_TG4_terms_change_revokes_before_any_review_DEFENCE_HOLDS(gate, direct_vm):
    g, calls = gate
    calls["watches"][7] = S.TW1_TARGET
    vid = g.add_vendor("Acme Cloud", 7)
    g.review(vid)
    calls["watches"][7] = dict(S.ACME_REAL, versions=2)
    assert g.is_approved(vid) is False
    calls["changed_since"] = ["ARBITRATION", "CLASS_WAIVER"]
    out = g.review(vid)
    assert out["status"] == "revoked" and out["reasons"] == ["ARBITRATION", "CLASS_WAIVER"]


def test_TG5_stale_reading_fails_closed_DEFENCE_HOLDS(gate, direct_vm):
    g, calls = gate
    calls["watches"][7] = S.TW1_TARGET
    vid = g.add_vendor("Acme Cloud", 7)
    g.review(vid)
    set_tx_time(direct_vm, "2026-12-09T20:00:00Z")          # > 168 h after the reading
    assert g.is_approved(vid) is False


def test_TG6_vendor_list_spam_is_free_FINDING(gate, direct_vm, direct_bob):
    """Anyone can append vendors; list_vendors() returns them all in one call."""
    g, calls = gate
    direct_vm.sender = direct_bob
    for i in range(300):
        g.add_vendor(f"spam {i}", 2)
    assert len(g.list_vendors()) == 300
