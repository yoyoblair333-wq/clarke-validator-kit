"""
Direct-mode tests for contracts/terms_gate.py.

Direct mode has no second contract runtime, so TermsGate's cross-contract
calls are answered by a gl_call hook: CallContract returns canned TermsWatch
view results (get_watch / changed_since), PostMessage calls are recorded.
"""

from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
GATE = str(ROOT / "patched" / "terms_gate.py")   # was contracts/terms_gate.py
TW = "0x" + "22" * 20
NOW = "2026-11-29T12:00:00Z"

CLAUSES = ["ARBITRATION", "CLASS_WAIVER", "AUTO_RENEWAL", "DATA_SALE", "AI_TRAINING",
           "UNILATERAL_CHANGE", "LIABILITY_CAP", "TERMINATION_AT_WILL"]


def clauses(**present):
    out = {c: "ABSENT" for c in CLAUSES}
    out.update(present)
    return out


def watch(versions=1, status="READ", last="2026-11-29T10:00:00Z", **labels):
    return {"id": 7, "versions": versions, "last_status": status, "last_check": last,
            "clauses": clauses(**labels) if versions else {}}


@pytest.fixture
def gate(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    g = direct_deploy(GATE, TW, ["ARBITRATION", "class_waiver"], 48)
    set_tx_time(direct_vm, NOW)
    calls = {"view": [], "post": [], "get_watch": watch(), "changed_since": []}
    from genlayer.py import calldata

    def hook(vm, request):
        if "CallContract" in request:
            cd = request["CallContract"]["calldata"]
            calls["view"].append(cd)
            return bytes([0]) + calldata.encode(calls[cd["method"]])
        if "PostMessage" in request:
            calls["post"].append(request["PostMessage"])
            return {"ok": None}
        return None
    direct_vm._gl_call_hook = hook
    return g, calls


def test_policy_normalised(gate):
    g, _ = gate
    p = g.get_policy()
    assert p["terms_watch"] == TW and p["forbidden"] == ["ARBITRATION", "CLASS_WAIVER"]
    assert p["max_age_h"] == 48 and p["vendors"] == 0


def test_approve_clean_terms(gate):
    g, calls = gate
    vid = g.add_vendor("Acme Hosting", 7)
    assert g.get_vendor(vid)["status"] == "pending" and g.is_approved(vid) is False
    out = g.review(vid)
    assert out["status"] == "approved" and out["approved_version"] == 1 and out["reasons"] == []
    assert out["reading_at"] == "2026-11-29T10:00:00Z" and out["reviewed_at"] == NOW
    assert g.is_approved(vid) is True
    assert calls["view"][-1] == {"method": "get_watch", "args": [7]}


def test_reject_forbidden_clause(gate):
    g, calls = gate
    calls["get_watch"] = watch(ARBITRATION="PRESENT", LIABILITY_CAP="PRESENT")
    vid = g.add_vendor("Lockin SaaS", 7)
    out = g.review(vid)
    # LIABILITY_CAP is present but not in this policy: only ARBITRATION counts.
    assert out["status"] == "rejected" and out["reasons"] == ["ARBITRATION"]
    assert g.is_approved(vid) is False


def test_unclear_goes_to_human(gate):
    g, calls = gate
    calls["get_watch"] = watch(CLASS_WAIVER="UNCLEAR")
    vid = g.add_vendor("Vague Co", 7)
    out = g.review(vid)
    assert out["status"] == "needs_human" and out["reasons"] == ["CLASS_WAIVER"]
    assert g.is_approved(vid) is False


def test_revoked_when_terms_change(gate):
    g, calls = gate
    vid = g.add_vendor("Brightline Notes", 7)
    assert g.review(vid)["status"] == "approved"
    calls["get_watch"] = watch(versions=2, last="2026-11-29T11:00:00Z", ARBITRATION="PRESENT", CLASS_WAIVER="PRESENT")
    calls["changed_since"] = ["ARBITRATION", "CLASS_WAIVER"]
    out = g.review(vid)
    assert out["status"] == "revoked" and out["reasons"] == ["ARBITRATION", "CLASS_WAIVER"]
    assert out["approved_version"] == 1          # still shows what the approval was pinned to
    assert calls["view"][-1] == {"method": "changed_since", "args": [7, 1]}
    assert g.is_approved(vid) is False


def test_reapproved_after_fix(gate):
    g, calls = gate
    calls["get_watch"] = watch(ARBITRATION="PRESENT")
    vid = g.add_vendor("Fixer Inc", 7)
    assert g.review(vid)["status"] == "rejected"
    calls["get_watch"] = watch(versions=2, last="2026-11-29T11:30:00Z")
    out = g.review(vid)
    assert out["status"] == "approved" and out["approved_version"] == 2


def test_review_reverts_when_never_read(direct_vm, gate):
    g, calls = gate
    calls["get_watch"] = watch(versions=0, last="")
    vid = g.add_vendor("Unread Co", 7)
    with direct_vm.expect_revert("has not read this page"):
        g.review(vid)
    assert g.get_vendor(vid)["status"] == "pending"


@pytest.mark.parametrize("w,reason", [
    (watch(status="UNREADABLE"), "UNREADABLE"),
    (watch(last="2026-11-27T11:59:59Z"), "STALE_READING"),
])
def test_review_of_bad_reading_marks_unverified(gate, w, reason):
    g, calls = gate
    calls["get_watch"] = w
    vid = g.add_vendor("Stale Co", 7)
    out = g.review(vid)                      # no revert: the state change must stick
    assert out["status"] == "unverified" and out["reasons"] == [reason]
    assert g.is_approved(vid) is False


# -- fail-closed eligibility (steward request, Dec 2026) ----------------------

def approved_vendor(g):
    vid = g.add_vendor("GitHub", 7)
    assert g.review(vid)["status"] == "approved" and g.is_approved(vid) is True
    return vid


def test_approval_expires_without_any_review(direct_vm, gate):
    """An approved vendor stops being payable once its reading passes max_age_h."""
    g, calls = gate
    vid = approved_vendor(g)                              # reading 10:00, max age 48 h
    set_tx_time(direct_vm, "2026-12-01T09:59:59Z")        # 47 h 59 m 59 s old
    assert g.is_approved(vid) is True
    set_tx_time(direct_vm, "2026-12-01T10:00:01Z")        # 48 h 0 m 1 s old
    assert g.is_approved(vid) is False
    assert g.eligibility(vid) == {"eligible": False, "reason": "TermsWatch reading is older than 48 h"}
    assert g.get_vendor(vid)["status"] == "approved"      # nobody called review(); the view still refuses


def test_unreadable_latest_check_blocks_without_any_review(gate):
    """An approved vendor stops being payable when TermsWatch's latest check is UNREADABLE."""
    g, calls = gate
    vid = approved_vendor(g)
    calls["get_watch"] = watch(status="UNREADABLE", last="2026-11-29T11:30:00Z")
    assert g.is_approved(vid) is False
    assert g.eligibility(vid) == {"eligible": False, "reason": "TermsWatch's latest check was UNREADABLE"}


def test_stale_review_clears_an_existing_approval(direct_vm, gate):
    g, calls = gate
    vid = approved_vendor(g)
    set_tx_time(direct_vm, "2026-12-02T12:00:00Z")        # reading is now 74 h old
    out = g.review(vid)
    assert out["status"] == "unverified" and out["reasons"] == ["STALE_READING"]
    assert out["approved_version"] == 1                   # kept for the audit trail
    assert g.is_approved(vid) is False
    # Even if the clock is wound back inside the window, the stored status blocks payment.
    set_tx_time(direct_vm, NOW)
    assert g.is_approved(vid) is False
    assert g.eligibility(vid)["reason"] == "status is unverified"


def test_unreadable_review_clears_an_existing_approval(gate):
    g, calls = gate
    vid = approved_vendor(g)
    calls["get_watch"] = watch(status="UNREADABLE", last="2026-11-29T11:30:00Z")
    out = g.review(vid)
    assert out["status"] == "unverified" and out["reasons"] == ["UNREADABLE"]
    assert g.is_approved(vid) is False
    # A later good reading alone does not restore payment; review() has to run again.
    calls["get_watch"] = watch(last="2026-11-29T11:45:00Z")
    assert g.is_approved(vid) is False
    assert g.review(vid)["status"] == "approved" and g.is_approved(vid) is True


def test_new_terms_version_blocks_until_reviewed(gate):
    g, calls = gate
    vid = approved_vendor(g)
    calls["get_watch"] = watch(versions=2, last="2026-11-29T11:30:00Z")   # changed, still clean
    assert g.is_approved(vid) is False
    assert g.eligibility(vid)["reason"] == "terms changed since approval; review again"
    assert g.review(vid)["approved_version"] == 2 and g.is_approved(vid) is True


def test_unverified_then_forbidden_clause_is_a_revocation(gate):
    g, calls = gate
    vid = approved_vendor(g)
    calls["get_watch"] = watch(status="UNREADABLE", last="2026-11-29T11:30:00Z")
    assert g.review(vid)["status"] == "unverified"
    calls["get_watch"] = watch(versions=2, last="2026-11-29T11:45:00Z", ARBITRATION="PRESENT")
    calls["changed_since"] = ["ARBITRATION"]
    assert g.review(vid)["status"] == "revoked"


def test_unreachable_terms_watch_or_bad_clock_fail_closed(direct_vm, gate):
    g, calls = gate
    vid = approved_vendor(g)
    set_tx_time(direct_vm, "not-a-date")
    assert g.is_approved(vid) is False
    set_tx_time(direct_vm, NOW)
    assert g.is_approved(vid) is True
    calls["get_watch"] = "garbage"                        # TermsWatch answers with something unusable
    assert g.is_approved(vid) is False
    assert g.eligibility(vid)["reason"] == "TermsWatch has no reading"


def test_request_check_emits_to_terms_watch(gate):
    g, calls = gate
    vid = g.add_vendor("Acme Hosting", 7)
    g.request_check(vid)
    assert len(calls["post"]) == 1
    assert calls["post"][0]["calldata"] == {"method": "check", "args": [7]}


@pytest.mark.parametrize("args,msg", [(("", 1), "name must be"), (("x" * 81, 1), "name must be"),
                                      (("ok", 0), "watch_id must be"), (("ok", True), "watch_id must be")])
def test_add_vendor_bounds(direct_vm, gate, args, msg):
    g, _ = gate
    with direct_vm.expect_revert(msg):
        g.add_vendor(*args)


def test_unknown_vendor(direct_vm, gate):
    g, _ = gate
    with direct_vm.expect_revert("vendor not found"):
        g.is_approved(3)


@pytest.mark.parametrize("args,msg", [((TW, []), "at least one"), ((TW, ["NOPE"]), "unknown clause"),
                                      ((TW, ["ARBITRATION"], 0), "max_age_h"), ((TW, ["ARBITRATION"], 10**6), "max_age_h")])
def test_deploy_bounds(direct_vm, direct_deploy, direct_alice, args, msg):
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert(msg):
        direct_deploy(GATE, *args)


def test_list_vendors(gate):
    g, _ = gate
    g.add_vendor("A", 1)
    g.add_vendor("B", 2)
    assert [v["name"] for v in g.list_vendors()] == ["A", "B"]
