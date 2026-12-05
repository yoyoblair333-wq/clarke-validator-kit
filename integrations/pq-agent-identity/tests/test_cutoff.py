"""Cutoff logic: decided in code, with the anchor (not any claimed date) as the clock."""
import pytest

from pqagent.ns import core

C = core()
OPEN, CLOSED, CUT = C.PA_OPEN, C.PA_CLOSED, C.PA_CUTOFF


def act(phase, status="TIMELY", named=True, seq=True, cl=True, pqp=True, pq=True, idx="FRESH"):
    return C.pa_action_decision(phase, status, named, seq, cl, pqp, pq, idx)[:2]


@pytest.mark.parametrize("phase", [OPEN, CLOSED])
def test_before_cutoff_classical_suffices(phase):
    assert act(phase, pqp=False, pq=False, idx="NONE") == (True, "OK")
    assert act(phase, status=None, named=False, pqp=False, pq=False, idx="NONE") == (True, "OK")
    assert act(phase, cl=False, pqp=False, pq=False, idx="NONE") == (False, "E_CLASSICAL_SIG")
    assert act(phase, pq=False, idx="NONE") == (False, "E_PQ_SIG")       # a bad companion is never ignored


def test_after_cutoff_classical_alone_is_a_reject():
    assert act(CUT, pqp=False, pq=False, idx="NONE") == (False, "E_NO_PQ_COMPANION")
    assert act(CUT, pq=False, idx="NONE") == (False, "E_PQ_SIG")
    assert act(CUT, cl=False) == (True, "OK")                          # classical neither needed nor sufficient
    assert act(CUT, status=None, named=False) == (False, "E_NO_BINDING")
    assert act(CUT, status="LATE_PENDING") == (False, "E_BINDING_NOT_CONFIRMED")
    assert act(CUT, status="LATE_REJECTED") == (False, "E_BINDING_NOT_CONFIRMED")
    assert act(CUT, status="COMPROMISED") == (False, "E_KEY_COMPROMISED")
    assert act(CUT, status="LATE_CONFIRMED") == (True, "OK")
    assert act(CUT, named=False) == (False, "E_BINDING_NOT_IN_FORCE")
    assert act(CUT, seq=False) == (False, "E_SEQ")


def test_register_phases():
    r = lambda ph, **k: C.pa_register_decision(ph, k.get("cur"), k.get("replay", False), k.get("seq", True),
                                               k.get("cl", True), k.get("idx", "FRESH"), k.get("pq", True), k.get("dup", False))
    assert r(OPEN) == (True, "OK", "TIMELY")
    assert r(CLOSED) == (True, "OK", "LATE_PENDING")
    assert r(CUT)[:2] == (False, "E_LATE_AFTER_CUTOFF")
    assert r(OPEN, cur="TIMELY")[:2] == (False, "E_ALREADY_BOUND")
    assert r(CLOSED, cur="LATE_REJECTED") == (True, "OK", "LATE_PENDING")
    assert r(OPEN, replay=True)[:2] == (False, "E_REPLAY")
    assert r(OPEN, cl=False)[:2] == (False, "E_CLASSICAL_SIG")
    assert r(OPEN, pq=False)[:2] == (False, "E_POP")
    assert r(OPEN, dup=True)[:2] == (False, "E_DUP_KEY")


def test_rotation():
    rot = lambda ph, **k: C.pa_rotate_decision(ph, k.get("cur", "TIMELY"), False, True, k.get("cl", True),
                                               k.get("old", True), "FRESH", True, "FRESH", False)
    assert rot(CUT, cl=False) == (True, "OK")
    assert rot(OPEN, cl=False) == (False, "E_CLASSICAL_SIG")
    assert rot(CUT, old=False) == (False, "E_OLD_PQ_SIG")
    assert rot(CUT, cur="COMPROMISED") == (False, "E_KEY_COMPROMISED")
    assert rot(CUT, cur="LATE_PENDING") == (False, "E_NO_ACTIVE_BINDING")


def test_control_verdicts():
    pq = {"claimant": "0x" + "aa" * 20, "classical_ok": False, "pq_ok": True, "idx": "FRESH"}
    cl = {"claimant": "0x" + "bb" * 20, "classical_ok": True, "pq_ok": False, "idx": "NONE"}
    v = lambda ph, st, cs: C.pa_control_verdict(ph, st, cs)["verdict"]
    assert v(CLOSED, "TIMELY", [pq, cl]) == "NOT_APPLICABLE_BEFORE_CUTOFF"
    assert v(CUT, "TIMELY", [pq, cl]) == "CONTROL_CONFIRMED"
    assert C.pa_control_verdict(CUT, "TIMELY", [pq, cl])["winner"] == pq["claimant"]
    assert v(CUT, "TIMELY", [cl]) == "NO_VALID_CLAIM"
    assert v(CUT, "COMPROMISED", [pq]) == "FROZEN"
    assert v(CUT, None, [cl]) == "NO_PQ_AUTHORITY"
    assert v(CUT, "TIMELY", [pq, dict(pq, claimant="0x" + "cc" * 20)]) == "FROZEN"
    assert v(CUT, "TIMELY", [dict(pq, idx="REUSE")]) == "FROZEN"


def test_policy_must_predate():
    pol = [{"sha256": "ab", "anchor": 5}]
    assert C.pa_policy_anchored(pol, "ab", 6) and not C.pa_policy_anchored(pol, "ab", 5)
    assert not C.pa_policy_anchored(pol, "cd", 99)


def test_status_table():
    assert C.PA_STATUS_RESPONSE[C.pa_identity_status(CUT, "TIMELY")] == 100
    assert C.PA_STATUS_RESPONSE[C.pa_identity_status(CUT, "LATE_CONFIRMED")] == 60
    assert C.PA_STATUS_RESPONSE[C.pa_identity_status(OPEN, None)] == 50
    for st in (None, "LATE_PENDING", "LATE_REJECTED", "COMPROMISED"):
        assert C.PA_STATUS_RESPONSE[C.pa_identity_status(CUT, st)] == 0
