import random

from cdfuzz import ct, gen, specref, broken
from cdfuzz.ct import Addr


def test_spec_uleb_examples():
    for n, h in ((0, "00"), (1, "01"), (128, "8001")):
        b = bytearray()
        specref.enc_uleb(n, b)
        assert b.hex() == h


def test_spec_encodings_hand_checked():
    assert specref.encode(None).hex() == "00"
    assert specref.encode(False).hex() == "08"
    assert specref.encode(True).hex() == "10"
    assert specref.encode(1).hex() == "09"
    assert specref.encode(-1).hex() == "02"             # abs(-1)-1 = 0, tag 2
    assert specref.encode("a").hex() == "0c61"
    assert specref.encode(b"a").hex() == "0b61"
    assert specref.encode({"b": None, "a": None}).hex() == "16016100016200"
    assert specref.encode(Addr(bytes(20))).hex() == "18" + "00" * 20


def test_analyse_rules():
    assert specref.analyse(bytes.fromhex("8900"))[1] == ["OVERLONG"]
    assert specref.analyse(bytes.fromhex("16016100016110"))[1] == ["DUPKEY"]
    assert specref.analyse(bytes.fromhex("16016200016100"))[1] == ["UNSORTED"]
    assert specref.analyse(bytes.fromhex("0cff"))[1] == ["BADUTF8"]
    assert specref.analyse(bytes.fromhex("0c6100"))[1] == ["TRAILING"]
    assert specref.analyse(bytes.fromhex("0d" * 129 + "05"))[1] == ["DEPTH>128"]
    assert specref.analyse(bytes.fromhex("0d" * 127 + "05"))[1] == []
    assert specref.analyse(bytes.fromhex("1361"))[1] == ["TRUNC"]


def test_ct_roundtrip_including_surrogates_and_depth():
    v = {"\ud800": [1, -2**256, b"", "\U0001f600"], "": None, "k": {"z": True, "a": Addr(b"\x01" * 20)}}
    assert ct.loads(ct.dumps(v)) == v
    d = x = []
    for _ in range(3000):
        y = []
        x.append(y)
        x = y
    s = ct.dumps(d)
    assert ct.dumps(ct.loads(s)) == s


def test_generator_deterministic_and_counts():
    a = [r["ct"] for r in gen.generate(500, 7)]
    b = [r["ct"] for r in gen.generate(500, 7)]
    assert a == b
    rows = list(gen.generate(2000, 1))
    assert len(rows) == 2000
    assert sum(r["stratum"] == "map" for r in rows) == 460


def test_generator_never_forms_surrogate_pairs():
    rng = random.Random(3)
    for _ in range(3000):
        s = gen.rand_str(rng, 20, surrogates=True)
        for a, b in zip(s, s[1:]):
            assert not ("\ud800" <= a <= "\udbff" and "\udc00" <= b <= "\udfff")


def test_power_impls_really_differ():
    e16 = broken.load("broken-utf16sort")[0]
    v = {"\U00010000": 1, "�": 2}
    assert e16(v) != specref.encode(v)
    assert e16({"a": 1, "b": 2}) == specref.encode({"a": 1, "b": 2})
    neg = broken.load("broken-negoff")[0]
    assert neg(-5) != specref.encode(-5) and neg(5) == specref.encode(5)
    dec = broken.load("broken-overlong")[1]
    assert dec(bytes.fromhex("8900")) == 1
