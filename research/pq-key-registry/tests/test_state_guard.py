"""The leaf-index guard for stateful (LMS) keys: index reuse must be impossible through the CLI path."""
import json
import multiprocessing as mp
import shutil

import pytest

from pqreg import keys, lms
from pqreg.state import IndexReuseError, KeyExhaustedError, StatefulSigner

MASTER = b"\x22" * 32


def lms_key(tmp_path, label="g", types=(5, 3)):
    return keys.demo_pq_key(MASTER, label, "LMS-SHA256", lms_types=types, state_dir=str(tmp_path))


def test_sequential_indices_are_unique_and_persisted(tmp_path):
    k = lms_key(tmp_path)
    got = [k.sign(b"m%d" % i)[0] for i in range(6)]
    assert got == [0, 1, 2, 3, 4, 5]
    k2 = lms_key(tmp_path)               # a fresh process / object reads the same state file
    assert k2.sign(b"later")[0] == 6
    st = json.load(open(k.signer.path))
    assert st["next"] == 7 and len(st["used"]) == 7


def _worker(args):
    path, n = args
    s = StatefulSigner(path, "kid", 10, lambda q, m: b"")
    return [s.reserve(b"p%d-%d" % (id(s), i)) for i in range(n)]


def test_concurrent_reservations_never_collide(tmp_path):
    path = str(tmp_path / "kid.json")
    with mp.get_context("fork").Pool(4) as pool:
        out = pool.map(_worker, [(path, 25)] * 4)
    flat = [q for part in out for q in part]
    assert len(flat) == 100 and len(set(flat)) == 100 and max(flat) == 99


def test_restored_backup_is_defeated_by_chain_floor(tmp_path):
    k = lms_key(tmp_path)
    k.sign(b"a")
    backup = str(tmp_path / "backup.json")
    shutil.copy(k.signer.path, backup)
    q1, _ = k.sign(b"b")                  # index 1 used and seen on chain
    shutil.copy(backup, k.signer.path)    # operator restores yesterday's backup
    q_bad = k.signer._load()["next"]
    assert q_bad == 1                     # the file alone would hand out index 1 again ...
    q2, _ = k.sign(b"c", chain_floor=q1)  # ... but the registry's floor pushes it past
    assert q2 == q1 + 1


def test_second_machine_copy_is_defeated_by_chain_floor(tmp_path):
    a = lms_key(tmp_path / "a")
    b = lms_key(tmp_path / "b")           # same seed on a second machine, no state file there
    qa, _ = a.sign(b"from a")
    qb, _ = b.sign(b"from b", chain_floor=qa)
    assert qb != qa


def test_exhaustion_is_refused(tmp_path):
    k = lms_key(tmp_path)                 # H5: 32 leaves
    for i in range(32):
        k.signer.reserve(b"%d" % i)
    with pytest.raises(KeyExhaustedError):
        k.sign(b"one too many")
    assert k.signer.remaining() == 0


def test_resign_same_message_is_identical_and_other_message_refused(tmp_path):
    k = lms_key(tmp_path)
    q, sig = k.sign(b"payload")
    assert k.signer.sign_at_reserved(q, b"payload") == sig      # deterministic randomiser
    with pytest.raises(IndexReuseError):
        k.signer.sign_at_reserved(q, b"different payload")
    with pytest.raises(IndexReuseError):
        k.signer.sign_at_reserved(q + 5, b"never reserved")


def test_raw_reuse_is_detectable_and_bypass_is_test_only(tmp_path):
    k = lms_key(tmp_path)
    q, s1 = k.sign(b"first")
    s2 = k.unsafe_sign_at_for_test(q, b"second")               # what the guard prevents
    assert lms.lms_sig_index(s1) == lms.lms_sig_index(s2) == q
    assert lms.lms_verify(k.pk, b"first", s1) and lms.lms_verify(k.pk, b"second", s2)
    real = keys.PQKey("LMS-SHA256", {"I": "00" * 16, "seed": "01" * 32, "lmstype": 5, "otstype": 3},
                      test_only=False, state_dir=str(tmp_path / "real"))
    with pytest.raises(PermissionError):
        real.unsafe_sign_at_for_test(0, b"x")


def test_state_file_of_other_key_is_refused(tmp_path):
    k = lms_key(tmp_path, "one")
    k.sign(b"x")
    other = lms_key(tmp_path, "two")
    shutil.copy(k.signer.path, other.signer.path)
    with pytest.raises(IndexReuseError):
        other.sign(b"y")


def test_state_file_holds_no_secret(tmp_path):
    k = lms_key(tmp_path)
    k.sign(b"x")
    text = open(k.signer.path).read()
    assert k._seed.hex() not in text and k._ident.hex() not in text
