"""Minimal GenVM calldata decoder (enough for contract return values).

Header is a ULEB128 integer; low 3 bits = type, rest = payload:
0 special (0 null, 1 false, 2 true, 3 address+20 bytes), 1 non-negative int, 2 negative int (-v-1),
3 bytes(len), 4 str(len), 5 array(len), 6 map(len; keys are len-prefixed UTF-8).
A GenVM result is one leading status byte (0 = return) followed by one calldata value.
"""
import base64


def _uleb(b, i):
    n = shift = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << shift
        if x < 0x80:
            return n, i
        shift += 7


def _value(b, i):
    h, i = _uleb(b, i)
    t, v = h & 7, h >> 3
    if t == 0:
        if v == 3:
            return "0x" + b[i:i + 20].hex(), i + 20
        return {0: None, 1: False, 2: True}[v], i
    if t == 1:
        return v, i
    if t == 2:
        return -v - 1, i
    if t == 3:
        return b[i:i + v], i + v
    if t == 4:
        return b[i:i + v].decode("utf-8"), i + v
    if t == 5:
        out = []
        for _ in range(v):
            x, i = _value(b, i)
            out.append(x)
        return out, i
    if t == 6:
        out = {}
        for _ in range(v):
            n, i = _uleb(b, i)
            k = b[i:i + n].decode("utf-8")
            i += n
            out[k], i = _value(b, i)
        return out, i
    raise ValueError("unknown calldata type %d" % t)


def decode_result(b64):
    """base64 GenVM result -> returned value, or None if not a plain return."""
    if not b64:
        return None
    raw = base64.b64decode(b64)
    if not raw or raw[0] != 0:
        return None
    try:
        v, _ = _value(raw, 1)
    except (IndexError, ValueError, UnicodeDecodeError, KeyError):
        return None
    return v
