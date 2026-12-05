import hashlib
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREREG_SHA256 = "a6bf76e9e2663cd9768a9e6fd76dab29ca648b4022fc2965dd40a20db0f5984c"


def mod(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, "scripts", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def results():
    return json.load(open(os.path.join(HERE, "data", "results.json")))


def test_prereg_unchanged_since_registration():
    h = hashlib.sha256(open(os.path.join(HERE, "data", "prereg.json"), "rb").read()).hexdigest()
    assert h == PREREG_SHA256


def test_prereg_has_all_claims_with_point_and_range():
    p = json.load(open(os.path.join(HERE, "data", "prereg.json")))
    for c in ["C1", "C2", "C3", "C4"]:
        assert "point_estimate" in p["claims"][c] and "range" in p["claims"][c]
    assert "null_control" in p


def test_scheme_sizes_match_standards():
    s = json.load(open(os.path.join(HERE, "data", "sources", "scheme_sizes.json")))
    assert (s["ML-DSA-44"]["sig"], s["ML-DSA-44"]["pk"]) == (2420, 1312)          # FIPS 204 Table 2
    assert (s["SLH-DSA-SHA2-128s"]["sig"], s["SLH-DSA-SHA2-128s"]["pk"]) == (7856, 32)  # FIPS 205 Table 2
    assert (s["FN-DSA-512 (Falcon-512)"]["sig"], s["FN-DSA-512 (Falcon-512)"]["pk"]) == (666, 897)
    assert (s["leanSig/XMSS"]["sig"], s["leanSig/XMSS"]["pk"]) == (3112, 52)


def test_rlp_roundtrip_on_handmade_type2_tx():
    b = mod("budget")
    # 0x02 || rlp([chainId=4221, nonce=0, tip=0, fee=0x01312d00, gas=0x0117a7, to(20), value=0, data(4), [], 1, r(32), s(32)])
    to = bytes(range(20))
    data = bytes.fromhex("79ba5097")
    r_ = bytes([0x96] * 32)
    s_ = bytes([0x02] * 32)

    def enc(x):
        if isinstance(x, list):
            p = b"".join(enc(y) for y in x)
            return bytes([0xc0 + len(p)]) + p if len(p) <= 55 else bytes([0xf8, len(p)]) + p
        if len(x) == 1 and x[0] < 0x80:
            return x
        return bytes([0x80 + len(x)]) + x
    fields = [(4221).to_bytes(2, "big"), b"", b"", bytes.fromhex("01312d00"), bytes.fromhex("0117a7"), to, b"", data, [], b"\x01", r_, s_]
    raw = b"\x02" + enc(fields)
    dec, end = b.rlp_decode(raw, 1)
    assert end == len(raw) and len(dec) == 12 and dec[7] == data and dec[10] == r_
    payload = sum(b.item_len(x) for x in dec)
    assert 1 + b.list_prefix(payload) + payload == len(raw)
    assert sum(b.item_len(x) for x in dec[9:12]) == 1 + 33 + 33


def test_null_control_exact_decomposition_of_all_saved_raw_txs():
    nc = results()["null_control"]
    assert nc["n_raw_transactions"] == 75
    assert nc["exact_decomposition_matches"] == 75
    assert nc["vote_transactions_raw_saved"] is False


def test_per_round_formula_is_one_proposal_plus_two_votes_per_seat():
    r = results()["per_round_auth_bytes"]
    assert r["ECDSA-secp256k1"]["5"] == 11 * 65
    assert r["ML-DSA-44 | registered key"]["5"] == 11 * 2420
    assert r["ML-DSA-44 | key in every tx"]["7"] == 15 * (2420 + 1312)


def test_claims_reported_as_computed():
    c = results()["claims"]
    assert c["C1"]["pass"] and c["C3"]["pass"] and c["C4"]["pass"]
    assert c["C2"]["pass"] is False and c["C2"]["half_b_mldsa_above_50pct"] is True
    assert c["C4"]["observed"] > 13  # larger than any Bradbury committee seen


def test_nstar_monotone_in_signature_size():
    a = results()["aggregation"]
    assert a["N_star_vs_slhdsa128s"] < a["N_star_point"] < a["N_star_vs_mldsa44_registered"]
    lo, hi = a["N_star_range_over_sig_and_proof"]
    assert lo <= a["N_star_recursion_proof"] <= a["N_star_point"] <= hi


def test_independent_recompute_agrees():
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "recompute.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_leak_and_wording_scan_clean():
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "leak_scan.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
