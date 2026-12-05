"""Reference library: proofs, tamper detection, integer log2, weights and the draw rule."""
import itertools
import math
import random

import numpy as np
import pytest

from pqvrf import core, race

D = 5


@pytest.fixture(scope="module")
def tree():
    return core.Tree(b"\x01" * 32, 10, D)


def test_every_leaf_opens(tree):
    for e in range(10, 10 + 2 ** D):
        p = tree.proof(e)
        assert len(p) == core.pq_proof_len(D)
        assert core.pq_verify_proof(tree.root, 10, D, e, p) == tree.y(e)


def test_proof_size_depth16():
    assert core.pq_proof_len(16) == 548 <= 563


@pytest.mark.parametrize("pos", [4, 20, 35, 36, 60, 100, core.pq_proof_len(D) - 1])
def test_any_flipped_bit_rejected(tree, pos):
    p = bytearray(tree.proof(12))
    p[pos] ^= 0x80
    with pytest.raises(ValueError):
        core.pq_verify_proof(tree.root, 10, D, 12, bytes(p))


def test_tamper_codes(tree):
    other = core.Tree(b"\x02" * 32, 10, D)
    with pytest.raises(ValueError, match="E_EPOCH"):
        core.pq_verify_proof(tree.root, 10, D, 12, tree.proof(13))                  # wrong epoch
    with pytest.raises(ValueError, match="E_PROOF"):
        core.pq_verify_proof(tree.root, 10, D, 12, core.pq_u32(12) + tree.proof(11)[4:])   # reused leaf
    with pytest.raises(ValueError, match="E_PROOF"):
        core.pq_verify_proof(tree.root, 10, D, 12, other.proof(12))                 # substituted root
    with pytest.raises(ValueError, match="E_EPOCH"):
        core.pq_verify_proof(tree.root, 10, D, 9, core.pq_u32(9) + tree.proof(10)[4:])     # before first epoch
    with pytest.raises(ValueError, match="E_LEN"):
        core.pq_verify_proof(tree.root, 10, D, 12, tree.proof(12)[:-1])
    roots, firsts = {0: tree.root}, {0: 10}
    with pytest.raises(ValueError, match="E_UNKNOWN"):
        core.run_epoch(12, b"\x00" * 32, [(1, other.proof(12))], roots, firsts, {0: 1}, D, 1)
    with pytest.raises(ValueError, match="E_DUP"):
        core.run_epoch(12, b"\x00" * 32, [(0, tree.proof(12))] * 2, roots, firsts, {0: 1}, D, 1)


def test_epoch_out_of_key_range(tree):
    big = core.Tree(b"\x03" * 32, 1, 2)
    with pytest.raises(ValueError, match="E_EPOCH"):
        core.pq_verify_proof(big.root, 1, 2, 5, core.pq_u32(5) + big.proof(4)[4:])


def test_log2_fixed_point_accuracy():
    rnd = random.Random(1)
    for _ in range(2000):
        x = rnd.getrandbits(rnd.randint(1, 257)) + 1
        got = core.pq_log2_fp(x) / 2 ** 64
        assert abs(got - math.log2(x)) < 1e-12 * max(1, math.log2(x)) + 1e-15
    assert core.pq_log2_fp(1) == 0 and core.pq_log2_fp(2 ** 256) == 256 << 64


def test_isqrt():
    for n in list(range(2000)) + [10 ** 30 + 7, 2 ** 255 - 19, 42004 * 6 * 10 ** 17]:
        r = core.pq_isqrt(n)
        assert r * r <= n < (r + 1) ** 2


def test_weight_rule_alpha():
    assert core.pq_weight(10 ** 18, 0) == core.pq_isqrt(6 * 10 ** 17)
    assert core.pq_weight(0, 10 ** 18) == core.pq_isqrt(4 * 10 ** 17)


def successive_inclusion(w, k):
    """Exact inclusion probabilities of successive weighted sampling without replacement (enumeration)."""
    n = len(w)
    out = np.zeros(n)
    for seq in itertools.permutations(range(n), k):
        p, rest = 1.0, sum(w)
        for i in seq:
            p *= w[i] / rest
            rest -= w[i]
        for i in seq:
            out[i] += p
    return out


@pytest.mark.parametrize("w,k", [([1, 2, 3, 4], 2), ([5, 1, 1, 1, 2], 3), ([0.3, 0.3, 2.0], 1)])
def test_race_equals_successive_sampling(w, k):
    exact = successive_inclusion(w, k)
    integ = race.inclusion_all(w, k)
    assert np.allclose(exact, integ, atol=1e-9)
    assert abs(integ.sum() - k) < 1e-9


def test_hash_draw_frequencies_small_case():
    """2,000 hash-based draws on 4 validators: seat-1 frequencies within 4 sigma of w / sum(w)."""
    ws = {0: 1, 1: 4, 2: 9, 3: 16}
    first = [0] * 4
    for t in range(2000):
        rev = {i: core.pq_h(b"y", bytes([i]), t.to_bytes(4, "big")) for i in ws}
        first[core.pq_draw(rev, ws, core.pq_h(b"b", t.to_bytes(4, "big")), 2)[0]] += 1
    tot = sum(ws.values())
    for i, c in enumerate(first):
        p = ws[i] / tot
        assert abs(c - 2000 * p) < 4 * math.sqrt(2000 * p * (1 - p))


def test_tie_break_by_id():
    y = b"\x07" * 32
    assert core.pq_draw({3: y, 1: y}, {3: 5, 1: 5}, b"\x00" * 32, 2) == [1, 3]


def test_beacon_depends_on_who_revealed():
    a = core.pq_next_beacon(5, b"\x00" * 32, {0: b"\x01" * 32, 1: b"\x02" * 32})
    b = core.pq_next_beacon(5, b"\x00" * 32, {0: b"\x01" * 32})
    assert a != b
