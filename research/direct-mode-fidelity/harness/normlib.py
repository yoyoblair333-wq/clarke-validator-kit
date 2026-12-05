"""Value normal form shared by both sides of the comparison (stdlib only).

A value is turned into tagged JSON so that the comparison is type-aware, the way a
test's `assert result == expected` is:

    None               {"t": "null"}
    bool               {"t": "bool", "v": true}
    int (not bool)     {"t": "int", "v": "123"}          (string: ints are unbounded)
    str                {"t": "str", "v": "..."}           or {"t":"str","len":N,"sha256":...} when N > 4096
    bytes/bytearray    {"t": "bytes", "v": "00ff"}        or {"t":"bytes","len":N,"sha256":...}
    Address            {"t": "addr", "v": "abab..."}      (lower-case hex, no 0x)
    list (exactly)     {"t": "list", "v": [...]}
    dict (exactly, str keys)  {"t": "dict", "v": {"k": ...}}   (keys compared as a set, like ==)
    anything else      {"t": "other", "type": "<class name>", "repr": "<first 200 chars>"}

`from_python` runs inside the Direct Mode process on the raw object the test receives.
`from_readable` parses GenVM's human-readable calldata rendering (`calldata.to_str`
format: JSON plus `b#<hex>` and `addr#<hex>`), as studionet reports a write's result.
"""
import hashlib
import json

BIG = 4096


def _blob(t, raw_bytes, text=None):
    if len(raw_bytes) > BIG:
        return {"t": t, "len": len(text) if text is not None else len(raw_bytes),
                "sha256": hashlib.sha256(raw_bytes).hexdigest()}
    return {"t": t, "v": text if text is not None else raw_bytes.hex()}


def from_python(v):
    if v is None:
        return {"t": "null"}
    if type(v) is bool:
        return {"t": "bool", "v": v}
    if isinstance(v, int) and not isinstance(v, bool):
        return {"t": "int", "v": str(int(v))}
    if type(v) is str:
        return _blob("str", v.encode("utf-8"), v)
    if type(v) in (bytes, bytearray):
        return _blob("bytes", bytes(v))
    if type(v).__name__ == "Address" and hasattr(v, "as_bytes"):
        return {"t": "addr", "v": bytes(v.as_bytes).hex()}
    if type(v) is list:
        return {"t": "list", "v": [from_python(x) for x in v]}
    if type(v) is dict and all(type(k) is str for k in v):
        return {"t": "dict", "v": {k: from_python(x) for k, x in v.items()}}
    try:
        r = repr(v)
    except Exception as e:  # noqa: BLE001
        r = f"<repr failed: {type(e).__name__}>"
    return {"t": "other", "type": type(v).__name__, "repr": r[:200]}


class _P:
    def __init__(self, s):
        self.s, self.i = s, 0

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def val(self):
        self.ws()
        s, i = self.s, self.i
        if s.startswith("null", i):
            self.i += 4
            return {"t": "null"}
        if s.startswith("true", i):
            self.i += 4
            return {"t": "bool", "v": True}
        if s.startswith("false", i):
            self.i += 5
            return {"t": "bool", "v": False}
        if s.startswith("b#", i) or s.startswith("addr#", i):
            t = "bytes" if s[i] == "b" else "addr"
            j = i + (2 if t == "bytes" else 5)
            k = j
            while k < len(s) and s[k] in "0123456789abcdefABCDEF":
                k += 1
            self.i = k
            hx = s[j:k].lower()
            return _blob("bytes", bytes.fromhex(hx)) if t == "bytes" else {"t": "addr", "v": hx}
        if s[i] == '"':
            dec = json.JSONDecoder()
            v, end = dec.raw_decode(s, i)
            self.i = end
            return _blob("str", v.encode("utf-8"), v)
        if s[i] == "[":
            self.i += 1
            out = []
            self.ws()
            if self.s[self.i] == "]":
                self.i += 1
                return {"t": "list", "v": out}
            while True:
                out.append(self.val())
                self.ws()
                c = self.s[self.i]
                self.i += 1
                if c == "]":
                    return {"t": "list", "v": out}
                assert c == ",", (c, self.i)
        if s[i] == "{":
            self.i += 1
            out = {}
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
                return {"t": "dict", "v": out}
            while True:
                self.ws()
                dec = json.JSONDecoder()
                k, end = dec.raw_decode(self.s, self.i)
                self.i = end
                self.ws()
                assert self.s[self.i] == ":"
                self.i += 1
                out[k] = self.val()
                self.ws()
                c = self.s[self.i]
                self.i += 1
                if c == "}":
                    return {"t": "dict", "v": out}
                assert c == ",", (c, self.i)
        k = i
        if k < len(s) and s[k] == "-":
            k += 1
        while k < len(s) and s[k].isdigit():
            k += 1
        if k == i:
            raise ValueError(f"cannot parse readable at {i}: {s[i:i + 30]!r}")
        self.i = k
        return {"t": "int", "v": str(int(s[i:k]))}


def from_readable(s):
    p = _P(s)
    v = p.val()
    p.ws()
    if p.i != len(s):
        raise ValueError(f"trailing data at {p.i}")
    return v


def canon(n):
    """Canonical string of a normal-form value (dict key order ignored, like ==)."""
    return json.dumps(n, sort_keys=True, separators=(",", ":"))
