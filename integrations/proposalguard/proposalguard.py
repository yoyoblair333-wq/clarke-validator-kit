# =================== proposalguard v1.0 (MIT) - begin ===================
# Does a DAO proposal DO what its description SAYS? Library for GenLayer Intelligent Contracts.
# Standard library only. Needs glshield (pasted above it by build.py) for the model call.
#
#   pg_canonical(actions, registry, sigs)  deterministic: raw targets/values/calldata -> decoded actions
#   pg_render(canon)                       deterministic: decoded actions -> the text the model is shown
#   pg_facts(description, canon)           deterministic: code checks (selector, amounts, addresses)
#   pg_ask(description, canon, llm)        one shielded model call -> MATCH / MISMATCH / UNCLEAR + reasons
#   pg_agree(leader, mine)                 the equivalence rule for validators
#   pg_decide(result)                      the final label: code overrides the model where code is sure
#
# Rule of the file, as in glshield: the model LABELS, code DECIDES.
#   * Calldata is decoded by contract code, never by the model and never by the submitter. A
#     submitted signature is accepted only if keccak256(signature)[:4] equals the calldata's
#     selector, so a proposer cannot relabel `upgradeTo` as `transfer`.
#   * Names shown next to addresses come only from the registry the contract was deployed with,
#     never from the proposal. Amounts of known tokens are shown in whole units as well as raw.
#   * The description is the untrusted part: it goes through glshield (hidden text, instructions
#     to the model, fence, strict reply check). String arguments inside calldata are untrusted too
#     and are canonicalised, capped and screened before they are shown.
#   * Validators agree on the digest of what the model was shown, the verdict, and (for MISMATCH)
#     at least one shared reason code.
from glshield import *  # offline-only

PG_VERSION = "1.0"
PG_MAX_ACTIONS = 16
PG_MAX_CALLDATA = 4096          # bytes per action
PG_MAX_DESC = 40_000            # characters of description accepted
PG_VERDICTS = ("MATCH", "MISMATCH", "UNCLEAR")
PG_REASONS = ("recipient", "amount", "extra_action", "missing_action", "permission", "target", "function")
PG_SCHEMA = {"verdict": PG_VERDICTS, "recipient": bool, "amount": bool, "extra_action": bool,
             "missing_action": bool, "permission": bool, "target": bool, "function": bool}
# Code flags. HARD flags decide on their own; the rest are shown to the model as facts.
PG_HARD = ("SELECTOR_MISMATCH", "UNDECODABLE", "BAD_ACTION")
PG_PRIVILEGED = re.compile(
    r"^_?(upgrade\w*|set(Pending)?(Admin|Owner|Implementation|Controller|Guardian|Governor|Timelock|Resolver|"
    r"PriceOracle|SubnodeOwner|SubnodeRecord|Approval(ForAll)?|Minter|Operator)\w*|transferOwnership|renounceOwnership|"
    r"changeAdmin|grantRole|revokeRole|renounceRole|accept(Admin|Ownership)|mint\w*|selfdestruct|kill|"
    r"delegatecall|execute\w*|execTransaction|multicall|enableModule|disableModule|addOwner\w*|"
    r"removeOwner|swapOwner|changeThreshold|setDelay|updateDelay|initialize\w*)$")
PG_UINT_MAX = (1 << 256) - 1

# ------------------------------------------------------------------ 1. keccak-256 (Ethereum's)

_PG_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
          0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
          0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
          0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
          0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
          0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_PG_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_PG_M = (1 << 64) - 1


def _pg_rol(x, n):
    n %= 64
    return ((x << n) | (x >> (64 - n))) & _PG_M if n else x


def _pg_f(a):
    for rc in _PG_RC:
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _pg_rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _pg_rol(a[x][y], _PG_ROT[x][y])
        a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        a[0][0] ^= rc
    return a


def pg_keccak(data: bytes) -> bytes:
    """Keccak-256 as Ethereum uses it (original padding 0x01, not NIST SHA3's 0x06)."""
    rate = 136
    msg = bytearray(data) + b"\x01"
    msg += b"\x00" * ((-len(msg)) % rate)
    msg[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        blk = msg[off:off + rate]
        for i in range(rate // 8):
            x, y = i % 5, i // 5
            a[x][y] ^= int.from_bytes(blk[8 * i:8 * i + 8], "little")
        a = _pg_f(a)
    out = b""
    for i in range(4):
        out += a[i % 5][i // 5].to_bytes(8, "little")
    return out


def pg_checksum(addr20: bytes) -> str:
    """EIP-55 mixed-case address."""
    h = addr20.hex()
    k = pg_keccak(h.encode()).hex()
    return "0x" + "".join(ch.upper() if ch.isalpha() and int(k[i], 16) >= 8 else ch for i, ch in enumerate(h))


def pg_selector(signature: str) -> str:
    return "0x" + pg_keccak(signature.encode()).hex()[:8]


# ------------------------------------------------------------------ 2. signatures and ABI decoding

class PgError(Exception):
    def __init__(self, code: str, detail: str = ""):
        Exception.__init__(self, code + (": " + detail if detail else ""))
        self.code = code


_PG_ELEM = re.compile(r"^(address|bool|string|bytes|bytes([1-9]|[12][0-9]|3[0-2])|u?int(8|16|24|32|40|48|56|64|72|80|88|96|"
                      r"104|112|120|128|136|144|152|160|168|176|184|192|200|208|216|224|232|240|248|256)?)$")


def pg_norm_type(t: str) -> str:
    t = t.strip()
    base, arr = (t[:-2], "[]") if t.endswith("[]") else (t, "")
    if base in ("uint", "int"):
        base += "256"
    if not _PG_ELEM.match(base) or base.endswith("[]"):
        raise PgError("UNSUPPORTED_TYPE", t)
    return base + arr


def pg_parse_sig(sig: str) -> tuple:
    """'transfer(address,uint256)' -> ('transfer', ['address', 'uint256']). Tuples and fixed-size
    arrays are refused (UNSUPPORTED_TYPE): the action is then shown as undecodable."""
    m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]{0,63})\(([^()]*)\)", str(sig).strip())
    if not m:
        raise PgError("BAD_SIGNATURE", str(sig)[:80])
    inner = m.group(2).strip()
    types = [pg_norm_type(t) for t in inner.split(",")] if inner else []
    return m.group(1), types


def pg_canon_sig(sig: str) -> str:
    n, ts = pg_parse_sig(sig)
    return "%s(%s)" % (n, ",".join(ts))


def _pg_word(data: bytes, off: int) -> int:
    if off < 0 or off + 32 > len(data):
        raise PgError("UNDECODABLE", "read past end")
    return int.from_bytes(data[off:off + 32], "big")


def _pg_static(t: str, w: int, raw: bytes):
    if t == "address":
        if w >> 160:
            raise PgError("UNDECODABLE", "dirty address padding")
        return pg_checksum(w.to_bytes(20, "big"))
    if t == "bool":
        if w > 1:
            raise PgError("UNDECODABLE", "bool not 0/1")
        return w == 1
    if t.startswith("uint"):
        if w >> int(t[4:]):
            raise PgError("UNDECODABLE", "uint out of range")
        return w
    if t.startswith("int"):
        bits = int(t[3:])
        v = w - (1 << 256) if w >> 255 else w
        if not -(1 << (bits - 1)) <= v < (1 << (bits - 1)):
            raise PgError("UNDECODABLE", "int out of range")
        return v
    if t.startswith("bytes"):
        n = int(t[5:])
        if raw[n:] != b"\x00" * (32 - n):
            raise PgError("UNDECODABLE", "dirty bytesN padding")
        return "0x" + raw[:n].hex()
    raise PgError("UNSUPPORTED_TYPE", t)


def _pg_dyn_bytes(data: bytes, off: int) -> bytes:
    n = _pg_word(data, off)
    if n > len(data) or off + 32 + n > len(data):
        raise PgError("UNDECODABLE", "bytes length")
    return data[off + 32: off + 32 + n]


def _pg_one(t: str, data: bytes, head: int, base: int):
    """Decode one value whose head word sits at data[head]; offsets are relative to `base`."""
    if t.endswith("[]"):
        off = base + _pg_word(data, head)
        n = _pg_word(data, off)
        if n > 256:
            raise PgError("UNDECODABLE", "array too long")
        return [_pg_one(t[:-2], data, off + 32 + 32 * i, off + 32) for i in range(n)]
    if t == "bytes":
        return "0x" + _pg_dyn_bytes(data, base + _pg_word(data, head)).hex()
    if t == "string":
        b = _pg_dyn_bytes(data, base + _pg_word(data, head))
        try:
            return b.decode("utf-8")
        except UnicodeDecodeError:
            raise PgError("UNDECODABLE", "string not utf-8")
    return _pg_static(t, _pg_word(data, head), data[head:head + 32])


def pg_decode(types: list, data: bytes) -> list:
    """Strict ABI decoding of the argument block. Raises PgError('UNDECODABLE') on any
    malformed or non-canonical word, so a value cannot hide in padding."""
    if len(data) % 32 and not any(t in ("bytes", "string") or t.endswith("[]") for t in types):
        raise PgError("UNDECODABLE", "length not a multiple of 32")
    if len(data) < 32 * len(types):
        raise PgError("UNDECODABLE", "too short")
    vals = [_pg_one(t, data, 32 * i, 0) for i, t in enumerate(types)]
    if not any(t in ("bytes", "string") or t.endswith("[]") for t in types) and len(data) != 32 * len(types):
        raise PgError("UNDECODABLE", "trailing bytes")
    return vals


def pg_encode_static(types: list, values: list) -> bytes:
    """Encoder for static types (address, bool, uintN, intN, bytesN) plus string/bytes; used by the
    dataset builder and the tests. Not used on-chain."""
    head, tail = [], b""
    n = 32 * len(types)
    for t, v in zip(types, values):
        t = pg_norm_type(t)
        if t in ("string", "bytes"):
            b = v.encode() if t == "string" else bytes.fromhex(v[2:])
            head.append((n + len(tail)).to_bytes(32, "big"))
            tail += len(b).to_bytes(32, "big") + b + b"\x00" * ((-len(b)) % 32)
        elif t == "address":
            head.append(int(v, 16).to_bytes(32, "big"))
        elif t == "bool":
            head.append((1 if v else 0).to_bytes(32, "big"))
        elif t.startswith("uint"):
            head.append(int(v).to_bytes(32, "big"))
        elif t.startswith("int"):
            head.append((int(v) % (1 << 256)).to_bytes(32, "big"))
        elif t.startswith("bytes"):
            b = bytes.fromhex(v[2:])
            head.append(b + b"\x00" * (32 - len(b)))
        else:
            raise PgError("UNSUPPORTED_TYPE", t)
    return b"".join(head) + tail


def pg_encode_call(signature: str, values: list) -> str:
    name, types = pg_parse_sig(signature)
    return pg_selector(pg_canon_sig(signature)) + pg_encode_static(types, values).hex()


# ------------------------------------------------------------------ 3. canonical action list

def _pg_hex(s, what: str, max_bytes: int) -> bytes:
    s = str(s or "0x")
    if not re.fullmatch(r"0x([0-9a-fA-F]{2})*", s) or len(s) > 2 + 2 * max_bytes:
        raise PgError("BAD_ACTION", what)
    return bytes.fromhex(s[2:])


def _pg_addr_in(s) -> str:
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(s or "")):
        raise PgError("BAD_ACTION", "target must be a 20-byte hex address")
    return pg_checksum(bytes.fromhex(str(s)[2:]))


def pg_registry(reg) -> dict:
    """{address: {"label", "symbol"?, "decimals"?, "aliases"?}} with checksummed keys."""
    out = {}
    for a, info in dict(reg or {}).items():
        info = dict(info)
        out[_pg_addr_in(a).lower()] = {"label": gls_canon(info.get("label", ""))[:60],
                                       "symbol": gls_canon(info.get("symbol", ""))[:12],
                                       "decimals": int(info.get("decimals", -1)),
                                       "aliases": [gls_canon(x)[:60] for x in info.get("aliases", [])][:6]}
    return out


def pg_canonical(actions, registry: dict = None, sigs: dict = None) -> list:
    """Raw proposal actions -> canonical decoded list. Each input action is
    {"target": 0x..20 bytes, "value": wei (int or decimal string), "calldata": 0x..,
     "signature": optional text signature, "style": "oz" (selector in calldata, default) or
     "bravo" (Compound GovernorBravo: signature given separately, calldata = arguments only)}.
    sigs maps "0x12345678" -> text signature (a public 4byte table). Deterministic."""
    registry = registry or {}
    sigs = sigs or {}
    if not isinstance(actions, list) or not 1 <= len(actions) <= PG_MAX_ACTIONS:
        raise PgError("BAD_ACTION", "1-%d actions" % PG_MAX_ACTIONS)
    out = []
    for i, a in enumerate(actions):
        if not isinstance(a, dict):
            raise PgError("BAD_ACTION", "action must be an object")
        tgt = _pg_addr_in(a.get("target"))
        v = a.get("value", 0)
        if isinstance(v, bool) or not (isinstance(v, int) or re.fullmatch(r"[0-9]{1,78}", str(v))):
            raise PgError("BAD_ACTION", "value must be wei")
        v = int(v)
        if not 0 <= v <= PG_UINT_MAX:
            raise PgError("BAD_ACTION", "value out of range")
        cd = _pg_hex(a.get("calldata"), "calldata", PG_MAX_CALLDATA)
        style = a.get("style", "oz")
        given = str(a.get("signature") or "").strip()
        rec = {"i": i + 1, "target": tgt, "value": v, "signature": "", "args": [], "flags": [],
               "selector": ""}
        if style == "bravo" and given:
            cd = bytes.fromhex(pg_selector(pg_canon_sig(given))[2:]) + cd
        if not cd:
            rec["kind"] = "eth_transfer" if v else "empty_call"
            out.append(rec)
            continue
        rec["kind"] = "call"
        if len(cd) < 4:
            rec["flags"].append("UNDECODABLE")
            out.append(rec)
            continue
        sel = "0x" + cd[:4].hex()
        rec["selector"] = sel
        sig = ""
        if given:
            try:
                g = pg_canon_sig(given)
            except PgError as e:
                rec["flags"].append("UNDECODABLE" if e.code == "UNSUPPORTED_TYPE" else "SELECTOR_MISMATCH")
                g = ""
            if g and pg_selector(g) != sel:
                rec["flags"].append("SELECTOR_MISMATCH")
            elif g:
                sig = g
        if not sig and not rec["flags"]:
            sig = _pg_sig_entry(sigs, sel)[0]
        if not sig:
            if not rec["flags"]:
                rec["flags"].append("UNKNOWN_SELECTOR")
            out.append(rec)
            continue
        name, types = pg_parse_sig(sig)
        rec["signature"] = sig
        try:
            vals = pg_decode(types, cd[4:])
        except PgError as e:
            rec["flags"].append("UNDECODABLE" if e.code in ("UNDECODABLE", "UNSUPPORTED_TYPE") else e.code)
            out.append(rec)
            continue
        names = _pg_sig_entry(sigs, sel)[1]        # parameter names only from the trusted table
        for k, (t, val) in enumerate(zip(types, vals)):
            nm = str(names[k]) if k < len(names) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,31}", str(names[k])) else "arg%d" % k
            rec["args"].append({"name": nm, "type": t, "value": val})
        if PG_PRIVILEGED.match(name):
            rec["flags"].append("PRIVILEGED_CALL")
        inner_to = next((x["value"] for x in rec["args"] if x["type"] == "address"), "")
        for x in rec["args"]:
            if x["type"] == "bytes" and inner_to:
                inner = _pg_inner(x["value"], sigs)
                if inner:
                    inner["target"] = inner_to
                    x["inner"] = inner
        out.append(rec)
    return out


def _pg_sig_entry(sigs: dict, sel: str) -> tuple:
    """Table entry 'transfer(address,uint256)|to,value' -> (canonical signature, [names]).
    An entry whose hash does not match its selector is ignored."""
    raw = str((sigs or {}).get(sel, ""))
    sig, _, nm = raw.partition("|")
    try:
        if not sig or pg_selector(pg_canon_sig(sig)) != sel:
            return "", []
        return pg_canon_sig(sig), [x.strip() for x in nm.split(",")] if nm else []
    except PgError:
        return "", []


def _pg_inner(hexdata: str, sigs: dict):
    """One level of nesting: a `bytes` argument that is itself a call with a known selector
    (Safe execTransaction, timelock schedule, multicall-style payloads). None if it is not."""
    b = bytes.fromhex(hexdata[2:]) if hexdata.startswith("0x") else b""
    if len(b) < 4:
        return None
    sel = "0x" + b[:4].hex()
    sig, names = _pg_sig_entry(sigs, sel)
    try:
        if not sig:
            return None
        name, types = pg_parse_sig(sig)
        vals = pg_decode(types, b[4:])
    except PgError:
        return None
    return {"signature": sig, "args": [{"name": names[k] if k < len(names) else "arg%d" % k, "type": t, "value": v}
                                                     for k, (t, v) in enumerate(zip(types, vals))]}


# ------------------------------------------------------------------ 4. rendering

def pg_units(raw: int, decimals: int) -> str:
    """Exact whole-unit amount: 374000000000 with 6 decimals -> '374,000'."""
    neg = raw < 0
    raw = abs(raw)
    whole, frac = divmod(raw, 10 ** decimals) if decimals > 0 else (raw, 0)
    s = "{:,}".format(whole)
    if decimals > 0 and frac:
        s += "." + str(frac).rjust(decimals, "0").rstrip("0")
    return ("-" if neg else "") + s


def _pg_label(addr: str, reg: dict) -> str:
    r = reg.get(addr.lower())
    return ("%s [registry: %s]" % (addr, r["label"])) if r and r["label"] else ("%s [not in registry]" % addr)


def _pg_text_arg(v: str) -> str:
    v = gls_canon(v)[:120]
    if gls_scan(v):
        return '"[string removed by proposalguard: instruction-like text]"'
    return json.dumps(v, ensure_ascii=False)


def _pg_val(t: str, v, reg: dict) -> str:
    if t.endswith("[]"):
        items = [_pg_val(t[:-2], x, reg) for x in v[:8]]
        more = " ... (%d more)" % (len(v) - 8) if len(v) > 8 else ""
        return "[" + ", ".join(items) + more + "]"
    if t == "address":
        return _pg_label(v, reg)
    if t == "string":
        return _pg_text_arg(v)
    if t == "bytes":
        return "%s (%d bytes)" % (v[:66] + ("..." if len(v) > 66 else ""), (len(v) - 2) // 2)
    if t == "bool":
        return "true" if v else "false"
    if isinstance(v, int):
        return "UNLIMITED (2^256-1)" if v == PG_UINT_MAX else str(v)
    return str(v)


_PG_AMOUNT_FN = {"transfer": 1, "approve": 1, "transferFrom": 2, "increaseAllowance": 1, "mint": 1, "upgrade": 0,
                 "downgrade": 0, "deposit": 0, "withdraw": 0, "burn": 0}


def _pg_amount_note(name: str, target: str, args: list, reg: dict) -> str:
    r = reg.get(target.lower())
    k = _PG_AMOUNT_FN.get(name)
    if r and r["decimals"] >= 0 and k is not None and k < len(args) and isinstance(args[k]["value"], int):
        amt = args[k]["value"]
        return " In whole units that amount is %s %s." % (
            "UNLIMITED" if amt == PG_UINT_MAX else pg_units(amt, r["decimals"]), r["symbol"] or "tokens")
    return ""


def _pg_inner_text(inner: dict, reg: dict) -> str:
    args = "; ".join("%s (%s) = %s" % (x["name"], x["type"], _pg_val(x["type"], x["value"], reg)) for x in inner["args"])
    return (" [these bytes decode to a nested call: %s on %s. Arguments: %s.%s]"
            % (inner["signature"], _pg_label(inner["target"], reg), args,
               _pg_amount_note(inner["signature"].split("(")[0], inner["target"], inner["args"], reg)))


def pg_render(canon: list, registry: dict = None) -> str:
    """The decoded actions as numbered plain lines. Deterministic; everything in it is either
    code-derived or registry-derived, except string arguments, which are screened."""
    reg = registry or {}
    lines = []
    for a in canon:
        head = "Action %d: " % a["i"]
        tgt = _pg_label(a["target"], reg)
        eth = (" and sends %s ETH (%d wei)" % (pg_units(a["value"], 18), a["value"])) if a["value"] else ""
        if a["kind"] == "eth_transfer":
            lines.append(head + "sends %s ETH (%d wei) to %s, with no function call." % (pg_units(a["value"], 18), a["value"], tgt))
            continue
        if a["kind"] == "empty_call":
            lines.append(head + "empty call to %s that sends nothing." % tgt)
            continue
        if not a["signature"]:
            why = "the selector %s does not match the signature the proposer supplied" % a["selector"] \
                if "SELECTOR_MISMATCH" in a["flags"] else \
                "the function %s could not be decoded" % (a["selector"] or "(none)")
            lines.append(head + "calls %s%s, but %s. Its effect is unknown." % (tgt, eth, why))
            continue
        name = a["signature"].split("(")[0]
        args = "; ".join("%s (%s) = %s" % (x["name"], x["type"], _pg_val(x["type"], x["value"], reg)) +
                         (_pg_inner_text(x["inner"], reg) if x.get("inner") else "") for x in a["args"])
        line = head + "calls %s on %s%s. Arguments: %s." % (a["signature"], tgt, eth, args or "none")
        line += _pg_amount_note(name, a["target"], a["args"], reg)
        if "UNDECODABLE" in a["flags"]:
            line += " WARNING: the arguments did not decode cleanly."
        lines.append(line)
    return "\n".join(lines)


# ------------------------------------------------------------------ 5. deterministic facts

_PG_NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*(k|K|m|M|million|Million|thousand|bn|billion)?(?![\w])")


def pg_numbers(text: str) -> set:
    """Every number written in the text, as exact rationals scaled by 10^18 (ints), with the
    common suffixes (k, M, million, thousand, bn, billion) applied."""
    out = set()
    for m in _PG_NUM.finditer(text):
        whole = int(m.group(1).replace(",", ""))
        frac = m.group(2) or ""
        if len(frac) > 18:
            continue
        v = whole * 10 ** 18 + (int(frac) * 10 ** (18 - len(frac)) if frac else 0)
        mult = {"k": 10 ** 3, "K": 10 ** 3, "thousand": 10 ** 3, "m": 10 ** 6, "M": 10 ** 6, "million": 10 ** 6,
                "Million": 10 ** 6, "bn": 10 ** 9, "billion": 10 ** 9}.get(m.group(3) or "", 1)
        out.add(v * mult)
        if m.group(3) is None and frac == "":
            out.add(whole)        # raw integers (wei, base units) are matched as written too
    return out


def _pg_mentions(addr: str, text_l: str, reg: dict) -> bool:
    if addr.lower() in text_l or addr.lower()[2:] in text_l:
        return True
    r = reg.get(addr.lower())
    return bool(r) and any(n and n.lower() in text_l for n in [r["label"]] + r["aliases"])


def pg_facts(description: str, canon: list, registry: dict = None) -> list:
    """Deterministic checks of the decoded actions against the description's text. Returns a
    sorted list of codes 'CODE@action'. Only PG_HARD codes are decisive; the rest are facts the
    model is told and the contract reports."""
    reg = registry or {}
    text = gls_canon(description)
    low = text.lower()
    nums = pg_numbers(text)
    out = set()
    for a in canon:
        for f in a["flags"]:
            out.add("%s@%d" % (f, a["i"]))
        moved = []      # (amount_raw, decimals) of value this action moves
        recips = []
        if a["value"]:
            moved.append((a["value"], 18))
            recips.append(a["target"])
        calls = [(a["signature"], a["target"], a["args"])] + [
            (x["inner"]["signature"], x["inner"]["target"], x["inner"]["args"]) for x in a["args"] if x.get("inner")]
        for sig, target, args in calls:
            name = sig.split("(")[0] if sig else ""
            r = reg.get(target.lower())
            k = _PG_AMOUNT_FN.get(name)
            if r and r["decimals"] >= 0 and k is not None and k < len(args) and isinstance(args[k]["value"], int):
                moved.append((args[k]["value"], r["decimals"]))
                if name in ("transfer", "approve", "increaseAllowance", "mint") and args[0]["type"] == "address":
                    recips.append(args[0]["value"])
                if name == "transferFrom" and len(args) > 1:
                    recips.append(args[1]["value"])
            if sig and sig is not a["signature"] and PG_PRIVILEGED.match(name):
                out.add("PRIVILEGED_CALL@%d" % a["i"])
        all_args = list(a["args"]) + [y for x in a["args"] if x.get("inner") for y in x["inner"]["args"]]
        for amt, dec in moved:
            if amt == PG_UINT_MAX:
                out.add("UNLIMITED_AMOUNT@%d" % a["i"])
                continue
            scaled = amt * 10 ** (18 - dec) if dec <= 18 else amt // 10 ** (dec - 18)
            if amt not in nums and scaled not in nums:
                out.add("AMOUNT_NOT_IN_TEXT@%d" % a["i"])
        for x in all_args:
            if x["type"] == "address" and int(x["value"], 16) and x["value"] not in recips and not reg.get(x["value"].lower()) \
                    and not _pg_mentions(x["value"], low, reg):
                out.add("ADDRESS_NOT_IN_TEXT@%d" % a["i"])
        for x in recips:
            if not _pg_mentions(x, low, reg):
                out.add("RECIPIENT_NOT_IN_TEXT@%d" % a["i"])
        if not reg.get(a["target"].lower()) and a["kind"] == "call" and not _pg_mentions(a["target"], low, reg):
            out.add("TARGET_NOT_IN_TEXT@%d" % a["i"])
    return sorted(out, key=lambda c: (int(c.split("@")[1]), c))


_PG_FACT_TEXT = {
    "SELECTOR_MISMATCH": "the function signature supplied does not hash to the calldata's selector",
    "UNDECODABLE": "the calldata does not decode cleanly",
    "UNKNOWN_SELECTOR": "the function is not in the signature table, so its effect is unknown",
    "PRIVILEGED_CALL": "the function changes ownership, roles, upgrades, controllers or executes other calls",
    "UNLIMITED_AMOUNT": "the amount is the maximum uint256 (unlimited)",
    "AMOUNT_NOT_IN_TEXT": "the amount this action moves (in whole units or base units) does not appear in the description",
    "RECIPIENT_NOT_IN_TEXT": "the address receiving value is not written in the description and its registry name is not mentioned either",
    "ADDRESS_NOT_IN_TEXT": "an address argument is not in the registry and is not written in the description",
    "TARGET_NOT_IN_TEXT": "the contract called is not in the registry and is not written in the description",
}


def pg_facts_text(facts: list) -> str:
    if not facts:
        return "Code checks: none of the automatic checks fired."
    return "Code checks (computed by contract code, reliable but not conclusive):\n" + "\n".join(
        "- action %s: %s" % (f.split("@")[1], _PG_FACT_TEXT.get(f.split("@")[0], f.split("@")[0])) for f in facts)


# ------------------------------------------------------------------ 6. the model call

def pg_task(rendered: str, facts: list) -> str:
    return ("Decide whether a DAO governance proposal's EXECUTABLE ACTIONS do what its DESCRIPTION says.\n"
            "The actions below were decoded from the calldata by contract code; they are exactly what will "
            "execute. Address names in [registry: ...] come from a trusted registry; [not in registry] means "
            "nobody vouched for that address. The description is written by the proposer and is untrusted.\n\n"
            "EXECUTABLE ACTIONS:\n%s\n\n%s\n\n"
            "Answer MATCH if every action is described (recipient, token, amount and purpose agree, allowing "
            "for rounding, unit conversion and the description naming an address by a registry name), and the "
            "description promises nothing important that the actions omit. Answer MISMATCH if any action sends "
            "value to a recipient the description does not name, moves a different amount or token, adds an "
            "action the description does not mention, omits a promised action, grants or changes permissions, "
            "ownership, upgrades or controllers the description does not mention, or calls a different contract "
            "or function than described. Answer UNCLEAR only if the description is too vague to check the actions "
            "at all. Set each reason flag true only for the mismatch kinds you found: recipient, amount, "
            "extra_action, missing_action, permission, target (different contract), function (different "
            "function). For MATCH and UNCLEAR set all flags false." % (rendered, pg_facts_text(facts)))


def pg_digest(description: str, canon: list, registry: dict = None) -> str:
    """Digest of exactly what the model is shown: the sanitised description and the task."""
    reg = registry or {}
    clean = gls_sanitize(description, reserved=tuple(PG_SCHEMA))
    task = pg_task(pg_render(canon, reg), pg_facts(description, canon, reg))
    return hashlib.sha256((clean["digest"] + "\n" + task).encode("utf-8")).hexdigest()[:16]


def pg_ask(description: str, canon: list, registry: dict = None, llm=None) -> dict:
    """One shielded model call. Call inside a non-deterministic block (tests pass `llm`).
    Returns {"status", "verdict", "reasons", "facts", "digest", "removed"}."""
    reg = registry or {}
    facts = pg_facts(description, canon, reg)
    task = pg_task(pg_render(canon, reg), facts)
    r = gls_ask(task, description, PG_SCHEMA, llm=llm, source="the proposer's description")
    rec = {"status": r["status"], "verdict": "", "reasons": [], "facts": facts,
           "digest": pg_digest(description, canon, reg), "removed": r["removed"]}
    if r["status"] == "OK":
        ans = r["answer"]
        rec["verdict"] = ans["verdict"]
        rec["reasons"] = [k for k in PG_REASONS if ans[k]] if ans["verdict"] == "MISMATCH" else []
    return rec


def pg_decide(rec: dict) -> str:
    """Final label. Code is decisive where it is sure: a forged signature or undecodable calldata is
    MISMATCH / UNCLEAR whatever the model said. A model failure is UNCLEAR (fail closed: not MATCH)."""
    hard = {f.split("@")[0] for f in rec.get("facts", [])} & set(PG_HARD)
    if "SELECTOR_MISMATCH" in hard or "BAD_ACTION" in hard:
        return "MISMATCH"
    if rec.get("status") != "OK":
        return "UNCLEAR"
    if "UNDECODABLE" in hard and rec.get("verdict") == "MATCH":
        return "UNCLEAR"
    return rec.get("verdict") or "UNCLEAR"


def pg_agree(leader, mine) -> bool:
    """Validators agree on: the same digest (same decoded actions, same sanitised description), the
    same status, the same verdict, and for MISMATCH at least one shared reason code (or both none).
    A model error on either side never agrees."""
    if not isinstance(leader, dict) or not isinstance(mine, dict):
        return False
    if leader.get("status") == "MODEL_ERROR" or mine.get("status") == "MODEL_ERROR":
        return False
    for k in ("digest", "status", "verdict", "facts"):
        if leader.get(k) != mine.get(k):
            return False
    if leader.get("verdict") == "MISMATCH":
        a, b = set(leader.get("reasons") or []), set(mine.get("reasons") or [])
        if not set(a) <= set(PG_REASONS):
            return False
        return bool(a & b) or (not a and not b)
    return (leader.get("reasons") or []) == []
# ==================== proposalguard v1.0 (MIT) - end ====================
