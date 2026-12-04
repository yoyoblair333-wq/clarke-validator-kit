"""A small, pure-Python Solidity ABI encoder/decoder: exactly the types ERC-8004's Validation
Registry uses (address, uint8, uint64, uint256, bytes32, bool, string, bytes, address[], bytes32[]).
No web3, no eth_abi: tests/test_abi.py checks every encoding byte for byte against eth_abi 6 and
against a Foundry-compiled registry on anvil. Keccak-256 comes from eth_hash.

    selector("validationResponse(bytes32,uint8,string,bytes32,string)") -> 4 bytes
    encode(types, values) -> bytes            decode(types, data) -> tuple
    calldata(signature, values) -> bytes      selector + encode(arg types parsed from signature)
"""
import re

from eth_hash.auto import keccak

STATIC = re.compile(r"^(address|bool|bytes32|uint(8|16|32|64|128|256))$")
DYNAMIC_ELEM = re.compile(r"^(address|bytes32|uint256)\[\]$")


class AbiError(ValueError):
    pass


def selector(signature: str) -> bytes:
    return keccak(signature.encode())[:4]


def arg_types(signature: str) -> list:
    m = re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\((.*)\)", signature)
    if not m:
        raise AbiError("bad signature")
    return [t for t in m.group(1).split(",") if t]


def _word_uint(v: int, bits: int) -> bytes:
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < 2 ** bits:
        raise AbiError("uint%d out of range" % bits)
    return v.to_bytes(32, "big")


def _static(t: str, v) -> bytes:
    if t == "address":
        if not isinstance(v, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", v):
            raise AbiError("bad address")
        return b"\x00" * 12 + bytes.fromhex(v[2:])
    if t == "bool":
        if not isinstance(v, bool):
            raise AbiError("bad bool")
        return _word_uint(int(v), 8)
    if t == "bytes32":
        b = bytes.fromhex(v[2:]) if isinstance(v, str) and v[:2] == "0x" else v
        if not isinstance(b, (bytes, bytearray)) or len(b) != 32:
            raise AbiError("bad bytes32")
        return bytes(b)
    return _word_uint(v, int(t[4:]))


def _pad(b: bytes) -> bytes:
    return b + b"\x00" * ((32 - len(b) % 32) % 32)


def _dynamic(t: str, v) -> bytes:
    if t == "string":
        if not isinstance(v, str):
            raise AbiError("bad string")
        b = v.encode("utf-8")
        return _word_uint(len(b), 256) + _pad(b)
    if t == "bytes":
        if not isinstance(v, (bytes, bytearray)):
            raise AbiError("bad bytes")
        return _word_uint(len(v), 256) + _pad(bytes(v))
    if DYNAMIC_ELEM.match(t):
        if not isinstance(v, (list, tuple)):
            raise AbiError("bad array")
        el = t[:-2]
        return _word_uint(len(v), 256) + b"".join(_static(el, x) for x in v)
    raise AbiError("unsupported type " + t)


def is_static(t: str) -> bool:
    return bool(STATIC.match(t))


def encode(types, values) -> bytes:
    """Head/tail encoding of a tuple (Solidity ABI spec, 'Formal Specification of the Encoding')."""
    if len(types) != len(values):
        raise AbiError("arity")
    heads, tails, off = [], [], 32 * len(types)
    for t, v in zip(types, values):
        if is_static(t):
            heads.append(_static(t, v))
        else:
            enc = _dynamic(t, v)
            heads.append(_word_uint(off, 256))
            tails.append(enc)
            off += len(enc)
    return b"".join(heads) + b"".join(tails)


def calldata(signature: str, values) -> bytes:
    return selector(signature) + encode(arg_types(signature), values)


def _read_word(data: bytes, at: int) -> bytes:
    if at < 0 or at + 32 > len(data):
        raise AbiError("short data")
    return data[at:at + 32]


def _dec_static(t: str, w: bytes):
    n = int.from_bytes(w, "big")
    if t == "address":
        if w[:12] != b"\x00" * 12:
            raise AbiError("dirty address")
        return "0x" + w[12:].hex()
    if t == "bool":
        if n > 1:
            raise AbiError("dirty bool")
        return bool(n)
    if t == "bytes32":
        return "0x" + w.hex()
    bits = int(t[4:])
    if n >= 2 ** bits:
        raise AbiError("dirty uint%d" % bits)
    return n


def decode(types, data: bytes) -> tuple:
    """Strict decoder: dirty high bits, out-of-range offsets and short data raise AbiError."""
    out = []
    for i, t in enumerate(types):
        w = _read_word(data, 32 * i)
        if is_static(t):
            out.append(_dec_static(t, w))
            continue
        off = int.from_bytes(w, "big")
        n = int.from_bytes(_read_word(data, off), "big")
        if t in ("string", "bytes"):
            if off + 32 + n > len(data):
                raise AbiError("short data")
            raw = data[off + 32:off + 32 + n]
            out.append(raw.decode("utf-8") if t == "string" else raw)
        elif DYNAMIC_ELEM.match(t):
            out.append([_dec_static(t[:-2], _read_word(data, off + 32 + 32 * k)) for k in range(n)])
        else:
            raise AbiError("unsupported type " + t)
    return tuple(out)


def decode_call(signature: str, data: bytes) -> tuple:
    if data[:4] != selector(signature):
        raise AbiError("selector")
    return decode(arg_types(signature), data[4:])


def event_topic(signature: str) -> str:
    return "0x" + keccak(signature.encode()).hex()
