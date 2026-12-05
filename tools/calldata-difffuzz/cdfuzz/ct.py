"""CT: the neutral text form every adapter (Python, JS, Rust) reads and writes.

One flat string, no nesting in JSON, so 2000-deep values cross process boundaries without any
JSON recursion limit. Prefix grammar:

    n | t | f | i<signed decimal>; | y<hex>; | s<hex of WTF-8>; | a<40 hex> | l<count>: item*
      | m<count>: (<key hex WTF-8>; item)*

Strings travel as WTF-8 (UTF-8 that may also carry lone surrogates as 3-byte sequences), so a lone
surrogate is representable in every language that can hold one. Maps keep their order: generator
order on the way in, wire order on the way out. Parsing and printing are iterative (no recursion).
"""
import sys

# CT carries ints in decimal; lift CPython's 4300-digit str<->int guard for the adapters only
# (it is not part of any codec under test; without this a 6,000-digit corpus int looked like a reject).
sys.set_int_max_str_digits(0)


class Addr:
    """Neutral address used by the generator and the spec reference."""
    __slots__ = ("raw",)

    def __init__(self, raw: bytes):
        assert len(raw) == 20
        self.raw = bytes(raw)

    def __eq__(self, o):
        return isinstance(o, Addr) and o.raw == self.raw

    def __hash__(self):
        return hash(self.raw)

    def __repr__(self):
        return "addr#" + self.raw.hex()


def wtf8(s: str) -> bytes:
    return s.encode("utf-8", "surrogatepass")


def unwtf8(b: bytes) -> str:
    return b.decode("utf-8", "surrogatepass")


def dumps(v, *, addr_bytes=None) -> str:
    """Native Python value -> CT. addr_bytes(x) returns 20 bytes if x is an address, else None."""
    out = []
    stack = [("v", v)]
    while stack:
        kind, x = stack.pop()
        if kind == "raw":
            out.append(x)
            continue
        a = addr_bytes(x) if addr_bytes else (x.raw if isinstance(x, Addr) else None)
        if a is not None:
            out.append("a" + bytes(a).hex())
        elif x is None:
            out.append("n")
        elif x is True:
            out.append("t")
        elif x is False:
            out.append("f")
        elif isinstance(x, int):
            out.append("i%d;" % x)
        elif isinstance(x, (bytes, bytearray, memoryview)):
            out.append("y" + bytes(x).hex() + ";")
        elif isinstance(x, str):
            out.append("s" + wtf8(x).hex() + ";")
        elif isinstance(x, dict) or hasattr(x, "items"):
            items = list(x.items())
            out.append("m%d:" % len(items))
            for k, val in reversed(items):
                stack.append(("v", val))
                stack.append(("raw", wtf8(k).hex() + ";"))
        elif isinstance(x, (list, tuple)):
            out.append("l%d:" % len(x))
            for val in reversed(x):
                stack.append(("v", val))
        else:
            raise TypeError("not CT-representable: %r" % type(x))
    return "".join(out)


def loads(s: str, *, mk_addr=Addr, mk_bytes=bytes, mk_map=dict, mk_list=list):
    """CT -> native Python value, iteratively. Factories let each adapter use its own types."""
    pos = 0
    n = len(s)
    root = []
    # frames: [container, remaining, pending_key, is_map]
    stack = [[root, 1, None, False]]

    def read_until(ch):
        nonlocal pos
        j = s.index(ch, pos)
        r = s[pos:j]
        pos = j + 1
        return r

    while True:
        top = stack[-1]
        if top[1] == 0:
            stack.pop()
            if not stack:
                break
            done = top[0]
            if top[3]:
                done = mk_map(done)
            elif mk_list is not list:
                done = mk_list(done)
            parent = stack[-1]
            if parent[3]:
                parent[0].append((parent[2], done))
            else:
                parent[0].append(done)
            parent[1] -= 1
            continue
        if top[3]:
            top[2] = unwtf8(bytes.fromhex(read_until(";")))
        c = s[pos]
        pos += 1
        if c in "lm":
            cnt = int(read_until(":"))
            stack.append([[], cnt, None, c == "m"])
            continue
        if c == "n":
            val = None
        elif c == "t":
            val = True
        elif c == "f":
            val = False
        elif c == "i":
            val = int(read_until(";"))
        elif c == "y":
            val = mk_bytes(bytes.fromhex(read_until(";")))
        elif c == "s":
            val = unwtf8(bytes.fromhex(read_until(";")))
        elif c == "a":
            val = mk_addr(bytes.fromhex(s[pos:pos + 40]))
            pos += 40
        else:
            raise ValueError("bad CT tag %r at %d" % (c, pos - 1))
        if top[3]:
            top[0].append((top[2], val))
        else:
            top[0].append(val)
        top[1] -= 1
    if pos != n:
        raise ValueError("CT trailing text")
    return root[0]

