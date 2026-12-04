"""The registry contract's rules, run under a CPython shim of the genlayer SDK (tests/gl_shim.py).

This exercises the exact built contract file (contracts/pq_key_registry.py); only the SDK is faked.
"""
import json
import os

import pytest

import gl_shim
from pqreg import keys
from pqreg.bundle import make_bundle, operator_sign
from pqreg.payload import ACT_REGISTER, ACT_REVOKE, ACT_ROTATE, SCHEME_IDS

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(HERE, "contracts", "pq_key_registry.py")
MASTER = b"\x33" * 32
REG = "0x" + "cc" * 20
CHAIN = 61999


def acct(label):
    from eth_account import Account
    priv = keys.derive_secp(MASTER, label)
    return priv, Account.from_key(priv).address.lower()


class World:
    def __init__(self, tmp_path, n=3):
        self.ns = gl_shim.load_contract(CONTRACT)
        self.UserError = gl_shim.UserError
        self.admin = acct("admin")
        self.vals = []
        for i in range(n):
            owner, operator = acct("owner%d" % i), acct("operator%d" % i)
            self.vals.append({"wallet": keys.derive_address(MASTER, "w%d" % i), "owner": owner, "operator": operator})
        vj = json.dumps([{"wallet": v["wallet"], "owner": v["owner"][1], "operator": v["operator"][1]} for v in self.vals])
        self.h = gl_shim.Harness(self.ns, self.admin[1], vj, registry=REG, chain_id=CHAIN)
        self.tmp = str(tmp_path)

    def key(self, label, scheme="LMS-SHA256"):
        return keys.demo_pq_key(MASTER, label, scheme, lms_types=(5, 3), state_dir=self.tmp)

    def vstate(self, i):
        v = self.h.view("get_validator", self.vals[i]["wallet"])
        return {"wallet": self.vals[i]["wallet"], "owner": v["owner"], "operator": v["operator"], "seq": v["seq"],
                "key_id": v["key_id"]}

    def bundle(self, i, action, new=None, old=None, **kw):
        floor_new = self.h.view("lms_floor", new.key_id) if new is not None else -1
        floor_old = self.h.view("lms_floor", old.key_id) if old is not None else -1
        return make_bundle(action, CHAIN, REG, self.vstate(i), self.vals[i]["operator"][0], new_key=new, old_key=old,
                           floor_new=floor_new, floor_old=floor_old, **kw)

    def send(self, i, b, sender=None):
        return self.h.call(sender or self.vals[i]["owner"][1], "submit", *b["args"])

    def reject(self, code, fn, *a, **kw):
        with pytest.raises(self.UserError) as e:
            fn(*a, **kw)
        assert code in str(e.value), str(e.value)
        return str(e.value)


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


@pytest.mark.parametrize("scheme", ["LMS-SHA256", "ML-DSA-44", "SLH-DSA-SHA2-128s"])
def test_register_each_scheme(w, scheme):
    k = w.key("reg-" + scheme, scheme)
    out = w.send(0, w.bundle(0, ACT_REGISTER, new=k))
    assert out["key_id"] == k.key_id and out["action"] == "register"
    v = w.h.view("get_validator", w.vals[0]["wallet"])
    assert v["status"] == "active" and v["seq"] == 1 and v["scheme"] == SCHEME_IDS[scheme]
    assert w.h.view("get_key", k.key_id)["pk"] == k.pk.hex()


def test_rotate_with_continuity_then_revoke_then_reregister(w):
    k1, k2, k3 = w.key("a"), w.key("b", "ML-DSA-44"), w.key("c")
    w.send(0, w.bundle(0, ACT_REGISTER, new=k1))
    out = w.send(0, w.bundle(0, ACT_ROTATE, new=k2, old=k1))
    assert out["old_key_signed"] is True
    assert w.h.view("get_key", k1.key_id)["status"] == "rotated"
    assert w.h.view("lms_floor", k1.key_id) == 1            # PoP at 0, rotation authorisation at 1
    w.send(0, w.bundle(0, ACT_REVOKE, old=k2))
    assert w.h.view("get_validator", w.vals[0]["wallet"])["status"] == "revoked"
    w.send(0, w.bundle(0, ACT_REGISTER, new=k3))
    st = w.h.view("status")
    assert st["by_status"] == {"active": 1, "none": 2} and st["actions"] == 4


def test_replay_of_old_bundle_rejected(w):
    k = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k)
    w.send(0, b)
    w.reject("E_SEQ", w.send, 0, b)


def test_cross_validator_replay_rejected(w):
    k = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k)
    args = list(b["args"])
    args[1] = w.vals[1]["wallet"]                     # same signatures, aimed at validator 1
    w.reject("E_OPERATOR_SIG", w.h.call, w.vals[1]["owner"][1], "submit", *args)


def test_cross_registry_or_chain_replay_rejected(w):
    k = w.key("a")
    v = w.vstate(0)
    for reg, chain in (("0x" + "dd" * 20, CHAIN), (REG, 4221)):
        b = make_bundle(ACT_REGISTER, chain, reg, v, w.vals[0]["operator"][0], new_key=k)
        w.reject("E_OPERATOR_SIG", w.send, 0, b)


def test_mismatched_key_rejected(w):
    real, claimed = w.key("real"), w.key("claimed")
    b = w.bundle(0, ACT_REGISTER, new=real, override_pk=claimed.pk)  # PoP by `real`, key says `claimed`
    w.reject("E_POP", w.send, 0, b)


def test_pop_by_other_scheme_key_rejected(w):
    real = w.key("real", "ML-DSA-44")
    other = w.key("other", "ML-DSA-44")
    b = w.bundle(0, ACT_REGISTER, new=real, override_pk=other.pk)
    w.reject("E_POP", w.send, 0, b)


def test_wrong_operator_signature_rejected(w):
    k = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k)
    digest = bytes.fromhex(b["meta"]["payload_sha256"])
    b["args"][7] = operator_sign(w.vals[1]["operator"][0], digest).hex()    # validator 1's operator
    w.reject("E_OPERATOR_SIG", w.send, 0, b)


def test_non_owner_sender_rejected(w):
    k = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k)
    w.reject("E_NOT_OWNER", w.send, 0, b, sender=w.vals[0]["operator"][1])
    w.reject("E_NOT_OWNER", w.send, 0, b, sender=w.admin[1])


def test_tampered_signature_rejected(w):
    for scheme in ("LMS-SHA256", "ML-DSA-44", "SLH-DSA-SHA2-128s"):
        k = w.key("t-" + scheme, scheme)
        b = w.bundle(0, ACT_REGISTER, new=k)
        sig = bytearray(bytes.fromhex(b["args"][5]))
        sig[len(sig) // 2] ^= 0x40
        b["args"][5] = bytes(sig).hex()
        w.reject("E_POP", w.send, 0, b)


def test_duplicate_key_rejected(w):
    k = w.key("a", "ML-DSA-44")
    w.send(0, w.bundle(0, ACT_REGISTER, new=k))
    w.reject("E_DUP_KEY", w.send, 1, w.bundle(1, ACT_REGISTER, new=k))     # same key for validator 1
    w.reject("E_DUP_KEY", w.send, 0, w.bundle(0, ACT_ROTATE, new=k, old=k))  # rotate to itself


def test_register_twice_and_rotate_without_key_rejected(w):
    k1, k2 = w.key("a"), w.key("b")
    w.reject("E_STATE", w.send, 0, w.bundle(0, ACT_ROTATE, new=k2, old=k1))
    w.send(0, w.bundle(0, ACT_REGISTER, new=k1))
    w.reject("E_STATE", w.send, 0, w.bundle(0, ACT_REGISTER, new=k2))


def test_index_reuse_rejected_then_reported(w):
    k1, k2 = w.key("a"), w.key("b")
    w.send(0, w.bundle(0, ACT_REGISTER, new=k1))                  # k1 leaf 0 = PoP
    b = w.bundle(0, ACT_ROTATE, new=k2, old=k1, old_sign=False)
    payload = bytes.fromhex(b["payload_hex"])
    forged = k1.unsafe_sign_at_for_test(0, payload)               # k1 leaf 0 again, other message
    b["args"][6] = forged.hex()
    w.reject("E_INDEX_REUSE", w.send, 0, b)
    # the guard rolled back; nothing changed
    assert w.h.view("get_validator", w.vals[0]["wallet"])["status"] == "active"
    # anyone can now prove the reuse
    out = w.h.call(w.vals[2]["owner"][1], "report_index_reuse", k1.key_id, payload.hex(), forged.hex())
    assert out["status"] == "compromised"
    assert w.h.view("get_validator", w.vals[0]["wallet"])["status"] == "compromised"
    assert w.h.view("get_key", k1.key_id)["status"] == "compromised"
    # a compromised validator re-registers a fresh key
    w.send(0, w.bundle(0, ACT_REGISTER, new=w.key("fresh")))


def test_report_without_evidence_rejected(w):
    k1 = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k1)
    w.send(0, b)
    w.reject("E_NO_EVIDENCE", w.h.call, w.vals[1]["owner"][1], "report_index_reuse", k1.key_id,
             b["payload_hex"], b["args"][5])                         # same message: not a reuse
    other = k1.unsafe_sign_at_for_test(7, b"unused leaf")
    w.reject("E_NO_EVIDENCE", w.h.call, w.vals[1]["owner"][1], "report_index_reuse", k1.key_id,
             b"unused leaf".hex(), other.hex())


def test_lock_in_requires_current_pq_key(w):
    k1, k2, k3 = w.key("a", "ML-DSA-44"), w.key("b", "ML-DSA-44"), w.key("c")
    w.send(0, w.bundle(0, ACT_REGISTER, new=k1))
    w.reject("E_ADMIN", w.h.call, w.vals[0]["owner"][1], "set_phase", 1)
    w.h.call(w.admin[1], "set_phase", 1)
    w.reject("E_PHASE", w.h.call, w.admin[1], "set_phase", 0)
    w.reject("E_LOCKED", w.send, 0, w.bundle(0, ACT_ROTATE, new=k2, old=k1, old_sign=False))
    w.reject("E_LOCKED", w.send, 0, w.bundle(0, ACT_REVOKE, old=k1, old_sign=False))
    out = w.send(0, w.bundle(0, ACT_ROTATE, new=k2, old=k1))
    assert out["old_key_signed"] and out["phase"] == "locked"
    wrong = w.bundle(0, ACT_ROTATE, new=k3, old=k1)                # signed by the retired key
    w.reject("E_OLD_SIG", w.send, 0, wrong)


def test_revoke_must_name_current_key(w):
    k1, k2 = w.key("a"), w.key("b")
    w.send(0, w.bundle(0, ACT_REGISTER, new=k1))
    b = w.bundle(0, ACT_REVOKE, old=k1, old_sign=False, override_pk=k2.pk)
    w.reject("E_PK", w.send, 0, b)


def test_malformed_inputs_rejected(w):
    k = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k)
    for idx, val, code in ((0, 9, "E_ACTION"), (1, "0x1234", "E_ADDR"), (1, "0x" + "ab" * 20, "E_UNKNOWN_VALIDATOR"),
                           (3, 0x0999, "E_SCHEME"), (4, "zz", "E_HEX"), (4, "00" * 10, "E_PK"),
                           (7, "00" * 65, "E_OPERATOR_SIG")):
        args = list(b["args"])
        args[idx] = val
        w.reject(code, w.h.call, w.vals[0]["owner"][1], "submit", *args)


def test_storage_report_counts_bytes(w):
    k1, k2 = w.key("a"), w.key("b", "ML-DSA-44")
    w.send(0, w.bundle(0, ACT_REGISTER, new=k1))
    w.send(1, w.bundle(1, ACT_REGISTER, new=k2))
    rep = w.h.view("storage_report")
    assert rep["keys"]["entries"] == 2 and rep["lms_used"]["entries"] == 1
    assert rep["per_key"][k2.key_id]["pk_bytes"] == 1312
    assert rep["per_key"][k1.key_id]["pk_bytes"] == len(k1.pk)
    assert rep["per_key"][k2.key_id]["stored_bytes"] > 2 * 1312


def test_log_head_is_reproducible(w):
    import hashlib
    k = w.key("a")
    b = w.bundle(0, ACT_REGISTER, new=k)
    w.send(0, b)
    head = hashlib.sha256(bytes(32) + hashlib.sha256(bytes.fromhex(b["payload_hex"])).digest()).hexdigest()
    assert w.h.view("status")["log_head"] == head
