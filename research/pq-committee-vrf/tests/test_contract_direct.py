"""The contract itself (gltest direct mode): registration, reveal, draw, the six tamper cases, onion baseline."""
import pytest
from Crypto.Hash import keccak

from conftest import CONTRACT
from pqvrf import core

D, K, N = 6, 3, 6          # small tree for speed; the live run uses depth 16, k 5, 48 validators


def kc(b):
    return keccak.new(digest_bits=256, data=b).digest()


@pytest.fixture
def setup(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(CONTRACT, D, K)
    trees = {i: core.Tree(bytes([i]) * 32, 1, D) for i in range(N)}
    stakes = {i: (i + 1) * 10 ** 23 for i in range(N)}
    reg = b"".join(core.pq_u16(i) + trees[i].root + stakes[i].to_bytes(16, "big") + (0).to_bytes(16, "big") for i in range(N))
    r = c.register_batch(reg)
    return c, trees, stakes, r, direct_vm


def ref_epoch(c, trees, stakes, e, beacon):
    items = [(i, trees[i].proof(e)) for i in trees]
    w = {i: core.pq_weight(stakes[i], 0) for i in trees}
    com, nxt, _ = core.run_epoch(e, beacon, items, {i: t.root for i, t in trees.items()}, {i: 1 for i in trees}, w, D, K)
    return items, com, nxt


def test_genesis_and_epochs_match_reference(setup):
    c, trees, stakes, r, vm = setup
    assert r["cur"] == 1 and r["first_epoch"] == 1
    beacon = core.pq_genesis_beacon([trees[i].root for i in range(N)], r["genesis_entropy"].encode())
    assert beacon.hex() == r["beacon"]
    for e in range(1, 6):
        items, com, nxt = ref_epoch(c, trees, stakes, e, beacon)
        out = c.reveal_epoch(e, core.encode_batch(items))
        assert out["committee"] == com and out["next_beacon"] == nxt.hex()
        assert c.epoch(e)["committee"] == com
        beacon = nxt
    assert c.info()["cur"] == 6


@pytest.mark.parametrize("case,code", [("wrong_epoch", "E_EPOCH"), ("wrong_path", "E_PROOF"), ("reused_leaf", "E_PROOF"),
                                       ("key_not_in_set", "E_UNKNOWN"), ("flipped_bit", "E_PROOF"),
                                       ("substituted_root", "E_ROOT_COMMITTED")])
def test_tamper_rejected_and_state_unchanged(setup, case, code):
    c, trees, stakes, r, vm = setup
    beacon = bytes.fromhex(r["beacon"])
    items, _, nxt = ref_epoch(c, trees, stakes, 1, beacon)
    c.reveal_epoch(1, core.encode_batch(items))
    e, v = 2, 3
    good = trees[v].proof(e)
    if case == "wrong_epoch":
        bad, fn = [(v, trees[v].proof(e + 1))], "reveal"
    elif case == "wrong_path":
        p = bytearray(good)
        p[36 + 32 * 2:68 + 32 * 2] = bytes(32)          # one sibling replaced
        bad, fn = [(v, bytes(p))], "reveal"
    elif case == "reused_leaf":
        old = trees[v].proof(e - 1)
        bad, fn = [(v, core.pq_u32(e) + old[4:])], "reveal"
    elif case == "key_not_in_set":
        out = core.Tree(b"\x77" * 32, 1, D)
        bad, fn = [(N, out.proof(e))], "reveal"
    elif case == "flipped_bit":
        p = bytearray(good)
        p[10] ^= 0x01
        bad, fn = [(v, bytes(p))], "reveal"
    else:
        bad, fn = None, "register"
    with vm.expect_revert(code):
        if fn == "reveal":
            c.reveal_epoch(e, core.encode_batch(bad))
        else:
            c.register_batch(core.pq_u16(0) + b"\x55" * 32 + (10 ** 23).to_bytes(16, "big") + bytes(16))
    assert c.info()["cur"] == 2
    items, com, _ = ref_epoch(c, trees, stakes, 2, nxt)
    assert c.reveal_epoch(2, core.encode_batch(items))["committee"] == com      # the honest batch still passes


def test_duplicate_root_and_late_registration(setup):
    c, trees, stakes, r, vm = setup
    with vm.expect_revert("E_DUP_ROOT"):
        c.register_batch(core.pq_u16(9) + trees[0].root + (10 ** 23).to_bytes(16, "big") + bytes(16))
    late = core.Tree(b"\x42" * 32, 3, D)                 # registered in epoch 1 -> first eligible epoch 3
    out = c.register_batch(core.pq_u16(9) + late.root + (10 ** 23).to_bytes(16, "big") + bytes(16))
    assert out["first_epoch"] == 3
    assert c.validator(9)["first_epoch"] == 3


def test_onion_baseline(setup):
    c, trees, stakes, r, vm = setup
    seeds = {i: bytes([0x80 + i]) * 32 for i in range(N)}
    chain = {i: [seeds[i]] for i in range(N)}
    for i in range(N):
        for _ in range(3):
            chain[i].append(kc(chain[i][-1]))
    out = c.register_onion(b"".join(core.pq_u16(i) + chain[i][3] for i in range(N)))
    beacon = core.pq_genesis_beacon([chain[i][3] for i in range(N)], ("onion" + out["entropy"]).encode())
    assert beacon.hex() == out["beacon"]
    w = {i: core.pq_weight(stakes[i], 0) for i in range(N)}
    for e in (1, 2, 3):
        rev = {i: chain[i][3 - e] for i in range(N)}
        res = c.reveal_onion(e, b"".join(core.pq_u16(i) + rev[i] for i in range(N)))
        assert res["committee"] == core.pq_draw(rev, w, beacon, K)
        beacon = core.pq_next_beacon(e, beacon, rev)
    with vm.expect_revert("E_ONION"):
        c.reveal_onion(4, core.pq_u16(0) + b"\x00" * 32)
