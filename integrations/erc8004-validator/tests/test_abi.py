"""relayer/abienc.py against eth_abi (byte for byte), against Solidity's abi.encodeCall (the vector
pinned in evm/test/ValidationRegistry.t.sol), and its own strict decoder (round trips)."""
import random
import re

import eth_abi
import pytest
from eth_utils import function_signature_to_4byte_selector

import abienc as A
from conftest import ROOT

RESP = "validationResponse(bytes32,uint8,string,bytes32,string)"
REQ = "validationRequest(address,uint256,string,bytes32)"
SIGS = [RESP, REQ, "getValidationStatus(bytes32)", "getSummary(uint256,address[],string)",
        "getAgentValidations(uint256)", "getValidatorRequests(address)"]


def eth(types, values):
    conv = [bytes.fromhex(v[2:]) if t == "bytes32" else v for t, v in zip(types, values)]
    return eth_abi.encode(types, conv)


@pytest.mark.parametrize("sig", SIGS)
def test_selectors_match_eth_utils(sig):
    assert A.selector(sig) == function_signature_to_4byte_selector(sig)


def test_known_selectors():
    assert A.selector(RESP).hex() == "3d659a96"
    assert A.selector(REQ).hex() == "aaf400c4"


def rand_value(rng, t):
    if t == "address":
        return "0x" + bytes(rng.getrandbits(8) for _ in range(20)).hex()
    if t == "bytes32":
        return "0x" + bytes(rng.getrandbits(8) for _ in range(32)).hex()
    if t == "bool":
        return rng.random() < 0.5
    if t.startswith("uint"):
        return rng.randrange(2 ** int(t[4:]))
    if t == "string":
        alphabet = "abc XYZ 0123 é ñ ü 中 ✓ \n\"{}"
        return "".join(rng.choice(alphabet) for _ in range(rng.choice([0, 1, 31, 32, 33, 64, 65, 200])))
    if t == "bytes":
        return bytes(rng.getrandbits(8) for _ in range(rng.choice([0, 1, 32, 33, 100])))
    if t == "address[]":
        return [rand_value(rng, "address") for _ in range(rng.randrange(4))]
    if t == "bytes32[]":
        return [rand_value(rng, "bytes32") for _ in range(rng.randrange(4))]
    raise AssertionError(t)


TYPESETS = [["bytes32", "uint8", "string", "bytes32", "string"], ["address", "uint256", "string", "bytes32"],
            ["uint256", "address[]", "string"], ["address", "uint256", "uint8", "bytes32", "string", "uint256"],
            ["uint64", "uint8"], ["bytes32[]"], ["bool", "bytes", "string", "uint16"]]


@pytest.mark.parametrize("types", TYPESETS)
def test_round_trip_and_byte_equality_with_eth_abi(types):
    rng = random.Random(8004 + len(types))
    for _ in range(200):
        vals = [rand_value(rng, t) for t in types]
        mine = A.encode(types, vals)
        conv = [[bytes.fromhex(x[2:]) for x in v] if t == "bytes32[]" else v for t, v in zip(types, vals)]
        assert mine == eth_abi.encode(types, [bytes.fromhex(v[2:]) if t == "bytes32" else c
                                              for t, v, c in zip(types, vals, conv)])
        back = A.decode(types, mine)
        norm = [v.lower() if t == "address" else ([x.lower() for x in v] if t == "address[]" else v)
                for t, v in zip(types, vals)]
        assert list(back) == norm


def test_eth_abi_decodes_our_response_calldata():
    v = ["0x" + "ab" * 32, 87, "genlayer://studionet/0xabc/get_evidence/0x" + "ab" * 32, "0x" + "cd" * 32, "gl:summarize"]
    data = A.calldata(RESP, v)
    out = eth_abi.decode(["bytes32", "uint8", "string", "bytes32", "string"], data[4:])
    assert out == (bytes.fromhex("ab" * 32), 87, v[2], bytes.fromhex("cd" * 32), "gl:summarize")
    assert A.decode_call(RESP, data) == tuple(v)


def test_python_vector_equals_the_solidity_test_vector():
    sol = (ROOT / "evm" / "test" / "ValidationRegistry.t.sol").read_text()
    get = lambda name: re.search(name + r' = (?:hex)?"([^"]*)"', sol).group(1)
    rh = re.search(r"RH = (0x[0-9a-f]{64})", sol).group(1)
    resp = re.search(r"RESP_HASH = (0x[0-9a-f]{64})", sol).group(1)
    data = A.calldata(RESP, [rh, 100, get("URI"), resp, get("TAG")])
    assert data.hex() == get("VECTOR")
    req = A.calldata(REQ, ["0x70997970C51812dc3A010C7d01b50e0d17dc79C8", 1, "data:,x", rh])
    assert req.hex() == get("REQUEST_VECTOR")


@pytest.mark.parametrize("types,vals", [
    (["uint8"], [256]), (["uint8"], [-1]), (["uint8"], [True]), (["address"], ["0x1234"]),
    (["bytes32"], ["0x" + "00" * 31]), (["string"], [b"x"]), (["bool"], [1]), (["uint8", "string"], [1])])
def test_encoder_refuses_bad_values(types, vals):
    with pytest.raises(A.AbiError):
        A.encode(types, vals)


def test_decoder_is_strict():
    good = A.encode(["address", "uint8", "bool"], ["0x" + "11" * 20, 5, True])
    with pytest.raises(A.AbiError):
        A.decode(["address"], b"\x01" + good[1:])                 # dirty high bytes
    with pytest.raises(A.AbiError):
        A.decode(["uint8"], (300).to_bytes(32, "big"))
    with pytest.raises(A.AbiError):
        A.decode(["bool"], (2).to_bytes(32, "big"))
    s = A.encode(["string"], ["hello"])
    with pytest.raises(A.AbiError):
        A.decode(["string"], s[:-32])                             # truncated tail
    with pytest.raises(A.AbiError):
        A.decode_call(RESP, b"\x00\x00\x00\x00" + s)


def test_utf8_and_word_boundaries():
    for s in ["", "a" * 31, "a" * 32, "a" * 33, "Sæther ✓ 中文", "x" * 1000]:
        d = A.encode(["string"], [s])
        assert d == eth_abi.encode(["string"], [s]) and A.decode(["string"], d) == (s,)
        assert len(d) % 32 == 0
