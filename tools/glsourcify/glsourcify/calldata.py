"""GenLayer calldata decoder, standard library only (SPEC.md section 6).

Format (genlayer-py 38dc2be, genlayer_py/abi/calldata): every value starts with a ULEB128 number whose
low 3 bits are the type. 0 = special (null 0x00, false 0x08, true 0x10, address 0x18 + 20 bytes),
1 = non-negative int, 2 = negative int (-(n)-1), 3 = bytes, 4 = UTF-8 string, 5 = array, 6 = map
(keys: ULEB128 length + UTF-8, sorted by the encoder). The value is the number shifted right by 3.
"""
import json


class CalldataError(ValueError):
    pass


def _uleb(buf, i):
    n = 0
    shift = 0
    while True:
        if i >= len(buf):
            raise CalldataError("truncated uleb128")
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n, i


def decode(buf):
    """bytes -> typed JSON value (see SPEC.md section 6). Raises CalldataError on malformed input."""
    v, i = _decode(bytes(buf), 0)
    if i != len(buf):
        raise CalldataError(f"{len(buf) - i} trailing bytes")
    return v


def _decode(buf, i):
    n, i = _uleb(buf, i)
    typ = n & 7
    val = n >> 3
    if typ == 0:
        if n == 0x00:
            return None, i
        if n == 0x08:
            return False, i
        if n == 0x10:
            return True, i
        if n == 0x18:
            if i + 20 > len(buf):
                raise CalldataError("truncated address")
            return {"$address": "0x" + buf[i:i + 20].hex()}, i + 20
        raise CalldataError(f"unknown special {n}")
    if typ == 1:
        return val, i
    if typ == 2:
        return -val - 1, i
    if typ in (3, 4):
        if i + val > len(buf):
            raise CalldataError("truncated bytes/str")
        raw = buf[i:i + val]
        if typ == 3:
            return {"$bytes": raw.hex()}, i + val
        return raw.decode("utf-8"), i + val
    if typ == 5:
        out = []
        for _ in range(val):
            x, i = _decode(buf, i)
            out.append(x)
        return out, i
    if typ == 6:
        out = {}
        for _ in range(val):
            klen, i = _uleb(buf, i)
            if i + klen > len(buf):
                raise CalldataError("truncated key")
            k = buf[i:i + klen].decode("utf-8")
            i += klen
            if k in out:
                raise CalldataError("duplicate key")
            out[k], i = _decode(buf, i)
        return out, i
    raise CalldataError(f"unknown type {typ}")


def normalize_typed(v):
    """Lower-case addresses and bytes hex so equal values have equal canonical JSON."""
    if isinstance(v, dict):
        if set(v) == {"$address"}:
            return {"$address": str(v["$address"]).lower()}
        if set(v) == {"$bytes"}:
            return {"$bytes": str(v["$bytes"]).lower()}
        return {k: normalize_typed(x) for k, x in v.items()}
    if isinstance(v, list):
        return [normalize_typed(x) for x in v]
    return v


def canonical_json(v):
    return json.dumps(normalize_typed(v), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def constructor_from_calldata(buf):
    """Deploy calldata -> {"args": [...], "kwargs": {...}}."""
    v = decode(buf)
    if not isinstance(v, dict) or set(v) - {"args", "kwargs"}:
        raise CalldataError("deploy calldata is not a map of args/kwargs")
    args = v.get("args", [])
    kwargs = v.get("kwargs", {})
    if not isinstance(args, list) or not isinstance(kwargs, dict):
        raise CalldataError("args must be a list and kwargs a map")
    return {"args": args, "kwargs": kwargs}


def constructor_from_claim(claim):
    """A claim is a list (positional args) or a map with optional args/kwargs."""
    if isinstance(claim, list):
        return {"args": claim, "kwargs": {}}
    if isinstance(claim, dict) and not set(claim) - {"args", "kwargs"}:
        return {"args": claim.get("args", []), "kwargs": claim.get("kwargs", {})}
    raise ValueError("constructor claim must be a list or {args, kwargs}")
