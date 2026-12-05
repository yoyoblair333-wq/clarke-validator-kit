"""Spec reference codec used by the harness to explain disagreements (not to decide them).

`analyse(b)` decodes leniently and lists every rule the bytes break, so a C2 disagreement can be
attributed to a root cause: OVERLONG (non-minimal ULEB128), TRAILING, DUPKEY, UNSORTED, BADUTF8,
TRUNC, BADTYPE (tag 7), BADSPECIAL (atom >= 4), DEPTH>128 (nesting the rc7 Rust decoder refuses).
verify.py does NOT import this file; it has its own decoder.
"""
from cdfuzz.ct import Addr

RULES = ("OVERLONG", "TRAILING", "DUPKEY", "UNSORTED", "BADUTF8", "TRUNC", "BADTYPE", "BADSPECIAL", "DEPTH>128",
         "HUGECOUNT")


def enc_uleb(i, out):
    if i == 0:
        out.append(0)
    while i > 0:
        c = i & 0x7F
        i >>= 7
        out.append(c | (0x80 if i else 0))


def encode(v, *, key_sort=None) -> bytes:
    """Spec encoder. key_sort(keys) may be overridden (power checks)."""
    out = bytearray()
    stack = [("v", v)]
    while stack:
        k, x = stack.pop()
        if k == "k":
            kb = x.encode("utf-8")
            enc_uleb(len(kb), out)
            out += kb
            continue
        if isinstance(x, Addr):
            out.append(0x18)
            out += x.raw
        elif x is None:
            out.append(0)
        elif x is True:
            out.append(0x10)
        elif x is False:
            out.append(0x08)
        elif isinstance(x, int):
            enc_uleb((x << 3) | 1 if x >= 0 else ((-x - 1) << 3) | 2, out)
        elif isinstance(x, (bytes, bytearray, memoryview)):
            x = bytes(x)
            enc_uleb((len(x) << 3) | 3, out)
            out += x
        elif isinstance(x, str):
            b = x.encode("utf-8")
            enc_uleb((len(b) << 3) | 4, out)
            out += b
        elif isinstance(x, dict):
            keys = key_sort(list(x)) if key_sort else sorted(x)
            enc_uleb((len(keys) << 3) | 6, out)
            for key in reversed(keys):
                stack.append(("v", x[key]))
                stack.append(("k", key))
        elif isinstance(x, (list, tuple)):
            enc_uleb((len(x) << 3) | 5, out)
            for y in reversed(x):
                stack.append(("v", y))
        else:
            raise TypeError(type(x))
    return bytes(out)


class _End(Exception):
    pass


def analyse(b: bytes, max_items=10_000_000):
    """Return (value, violated rules). value is None only when decoding could not complete (TRUNC,
    BADTYPE, BADSPECIAL, HUGECOUNT); otherwise it is the lenient decode (dict: last duplicate wins)."""
    viol = set()
    pos = 0
    n = len(b)

    def uleb():
        nonlocal pos
        r = sh = 0
        while True:
            if pos >= n:
                viol.add("TRUNC")
                raise _End()
            c = b[pos]
            pos += 1
            r |= (c & 0x7F) << sh
            if not c & 0x80:
                if c == 0 and sh:
                    viol.add("OVERLONG")
                return r
            sh += 7

    def take(k):
        nonlocal pos
        if pos + k > n:
            viol.add("TRUNC")
            raise _End()
        r = b[pos:pos + k]
        pos += k
        return r

    def text(raw):
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            viol.add("BADUTF8")
            return raw.decode("utf-8", "replace")

    # iterative decode; frames: [kind, remaining, container, prevkey, pendingkey]
    root = []
    stack = [["l", 1, root, None, None]]
    items = 0
    try:
        while stack:
            top = stack[-1]
            if top[1] == 0:
                stack.pop()
                if stack:
                    p = stack[-1]
                    val = top[2] if top[0] == "l" else dict(top[2])
                    if p[0] == "m":
                        p[2].append((p[4], val))
                    else:
                        p[2].append(val)
                continue
            top[1] -= 1
            if top[0] == "m":
                kb = take(uleb())
                key = text(kb)
                if top[3] is not None:
                    if kb == top[3]:
                        viol.add("DUPKEY")
                    elif kb < top[3]:
                        viol.add("UNSORTED")
                top[3] = kb
                top[4] = key
            code = uleb()
            t, m = code & 7, code >> 3
            if t == 0:
                if m > 3:
                    viol.add("BADSPECIAL")
                    raise _End()
                val = [None, False, True][m] if m < 3 else Addr(take(20))
            elif t == 1:
                val = m
            elif t == 2:
                val = -m - 1
            elif t == 3:
                val = take(m)
            elif t == 4:
                val = text(take(m))
            elif t in (5, 6):
                if len(stack) - 1 >= 128:
                    viol.add("DEPTH>128")
                if m > n - pos + 1:
                    viol.add("HUGECOUNT")
                    raise _End()
                items += m
                if items > max_items:
                    raise _End()
                stack.append(["l" if t == 5 else "m", m, [], None, None])
                continue
            else:
                viol.add("BADTYPE")
                raise _End()
            if top[0] == "m":
                top[2].append((top[4], val))
            else:
                top[2].append(val)
    except _End:
        return None, sorted(viol)
    if pos != n:
        viol.add("TRAILING")
    return root[0], sorted(viol)
