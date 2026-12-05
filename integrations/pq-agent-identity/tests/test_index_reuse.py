"""Stateful hash-based signatures: the signer-side guard refuses leaf reuse; the registry-side
rule turns a reused leaf (two different messages, both verifying) into a compromised key."""
import pytest

from pqagent import keys as K
from pqagent.ns import core

C = core()


def test_index_state():
    assert C.pa_index_state(None, "a") == "FRESH"
    assert C.pa_index_state("a", "a") == "REPLAY"
    assert C.pa_index_state("a", "b") == "REUSE"


def test_signer_guard_never_reuses(tmp_path):
    k = K.lms_key(K.master(), "t-guard", str(tmp_path))
    seen = {k.sign(b"m%d" % i)[0] for i in range(5)}
    assert len(seen) == 5
    k2 = K.lms_key(K.master(), "t-guard", str(tmp_path))       # "restored" key object, same state dir
    assert k2.sign(b"later")[0] not in seen


def test_signer_guard_respects_chain_floor(tmp_path):
    k = K.lms_key(K.master(), "t-floor", str(tmp_path))
    q, _ = k.signer.sign(b"m", chain_floor=40)
    assert q == 41


def test_two_messages_same_leaf_both_verify():
    k = K.lms_key(K.master(), "t-reuse")
    q, s1 = k.sign(b"first")
    s2 = k.unsafe_sign_at_for_test(q, b"second")
    assert C.pa_sig_index(s1) == C.pa_sig_index(s2) == q
    assert C.pa_pq_ok(C.PA_SCHEME_LMS, k.pk, b"first", s1) and C.pa_pq_ok(C.PA_SCHEME_LMS, k.pk, b"second", s2)


def test_unsafe_sign_refuses_real_keys():
    from pqreg.keys import PQKey
    k = PQKey("LMS-SHA256", {"I": "00" * 16, "seed": "11" * 32, "lmstype": 5, "otstype": 3}, test_only=False,
              state_dir="/tmp/pqagent-test-real")
    with pytest.raises(PermissionError):
        k.unsafe_sign_at_for_test(0, b"x")


@pytest.mark.parametrize("phase", [0, 2])
def test_action_decision_reuse_first(phase):
    ok, code, _ = C.pa_action_decision(phase, "TIMELY", True, True, True, True, True, "REUSE")
    assert (ok, code) == (False, "E_INDEX_REUSE")
    ok, code, _ = C.pa_action_decision(phase, "TIMELY", True, True, True, True, True, "REPLAY")
    assert (ok, code) == (False, "E_REPLAY")
