"""Deliberately broken implementations for the power checks (P1-P3). If the harness cannot tell
these apart from the real ones, a "0 divergences" result would mean nothing.

broken-utf16sort  encoder sorts map keys by UTF-16 code units (JavaScript's default sort) instead of
                  code points. Differs only when a key has a character above U+FFFF and another
                  key has one in U+E000..U+FFFF at the same position.
broken-negoff     encoder writes a negative int v as abs(v) instead of abs(v) - 1.
broken-overlong   decoder accepts a non-minimal ULEB128 (otherwise strict, like rc7 Python).
"""
from cdfuzz import specref
from cdfuzz.ct import Addr


def _utf16_sort(keys):
    return sorted(keys, key=lambda k: k.encode("utf-16-be", "surrogatepass"))


def _strict_decode(b, allow_overlong=False):
    v, viol = specref.analyse(bytes(b))
    viol = [x for x in viol if not (allow_overlong and x == "OVERLONG") and x != "DEPTH>128"]
    if viol:
        raise ValueError("rejected: " + ",".join(viol))
    return v


def _negoff_encode(v):
    out = bytearray(specref.encode(v))
    if isinstance(v, int) and not isinstance(v, bool) and v < 0:
        out = bytearray()
        specref.enc_uleb(((-v) << 3) | 2, out)
        return bytes(out)
    # for containers, rebuild with the bug applied at every negative leaf
    return bytes(_negoff_tree(v))


def _negoff_tree(v):
    out = bytearray()
    stack = [("v", v)]
    while stack:
        k, x = stack.pop()
        if k == "k":
            kb = x.encode("utf-8")
            specref.enc_uleb(len(kb), out)
            out += kb
        elif isinstance(x, int) and not isinstance(x, bool) and x < 0:
            specref.enc_uleb(((-x) << 3) | 2, out)
        elif isinstance(x, dict):
            keys = sorted(x)
            specref.enc_uleb((len(keys) << 3) | 6, out)
            for key in reversed(keys):
                stack.append(("v", x[key]))
                stack.append(("k", key))
        elif isinstance(x, (list, tuple)):
            specref.enc_uleb((len(x) << 3) | 5, out)
            for y in reversed(x):
                stack.append(("v", y))
        else:
            out += specref.encode(x)
    return out


def load(impl):
    ab = lambda x: x.raw if isinstance(x, Addr) else None  # noqa: E731
    if impl == "broken-utf16sort":
        return (lambda v: specref.encode(v, key_sort=_utf16_sort)), _strict_decode, Addr, ab
    if impl == "broken-negoff":
        return _negoff_encode, _strict_decode, Addr, ab
    if impl == "broken-overlong":
        return specref.encode, (lambda b: _strict_decode(b, allow_overlong=True)), Addr, ab
    raise SystemExit("unknown broken impl " + impl)
