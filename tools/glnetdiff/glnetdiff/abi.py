"""ABI normalization: identity keys and compared attributes (SPEC 1.1)."""
import hashlib
import re

KINDS = ("function", "event", "error", "constructor", "fallback", "receive")


def canon_type(p):
    t = p.get("type", "")
    if t.startswith("tuple"):
        suffix = t[len("tuple"):]
        inner = ",".join(canon_type(c) for c in p.get("components", []))
        return "(" + inner + ")" + suffix
    return t


def identity(e):
    kind = e.get("type", "function")
    if kind in ("fallback", "receive"):
        return kind
    ins = ",".join(canon_type(p) for p in e.get("inputs", []))
    if kind == "constructor":
        return "constructor(" + ins + ")"
    return "%s:%s(%s)" % (kind, e.get("name", ""), ins)


def attrs(e):
    kind = e.get("type", "function")
    a = {}
    if kind in ("function", "constructor", "fallback", "receive"):
        sm = e.get("stateMutability")
        if sm is None:  # legacy ABI fields
            sm = "payable" if e.get("payable") else ("view" if e.get("constant") else "nonpayable")
        a["mutability"] = sm
    if kind == "function":
        a["outputs"] = "(" + ",".join(canon_type(p) for p in e.get("outputs", [])) + ")"
    if kind == "event":
        a["anonymous"] = bool(e.get("anonymous", False))
        a["indexed"] = [bool(p.get("indexed", False)) for p in e.get("inputs", [])]
    return a


def normalize_abi(abi):
    """Return {identity: attrs}. Duplicate identities keep the first and are flagged."""
    out, dups = {}, []
    for e in abi:
        if not isinstance(e, dict):
            continue
        k = identity(e)
        if k in out:
            if out[k] != attrs(e):
                dups.append(k)
            continue
        out[k] = attrs(e)
    return out, dups


def runtime_code_hash(hexcode):
    if not hexcode or hexcode in ("0x", ""):
        return None
    h = hexcode[2:] if hexcode.startswith("0x") else hexcode
    # unlinked library placeholders (__$<34 hex>$__) become zero addresses
    h = re.sub(r"__\$[0-9a-fA-F]{34}\$__", "0" * 40, h)
    try:
        b = bytes.fromhex(h)
    except ValueError:
        return "unparsed:" + hashlib.sha256(h.encode()).hexdigest()
    if len(b) >= 2:
        n = int.from_bytes(b[-2:], "big")
        if 0 < n + 2 <= len(b):
            b = b[: -(n + 2)]
    return hashlib.sha256(b).hexdigest()


def kind_name(identity_key):
    if ":" not in identity_key:
        return identity_key.split("(")[0], identity_key.split("(")[0]
    kind, rest = identity_key.split(":", 1)
    return kind, rest.split("(")[0]
