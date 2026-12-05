# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""SourceRegistry: on-chain, appealable records of "is the code at this address the claimed source?".

attest(address, claimed_source): every validator fetches the contract's code itself (gen_getContractCode over
gl.nondet.web.post), runs the glsourcify canonicaliser below, and the validators agree by strict equality on
(source_match, on-chain sha256, on-chain canonical sha256, claimed canonical sha256, reasons). The record is stored.
See ../SPEC.md. The block between the BEGIN/END markers is a byte-for-byte copy of ../glsourcify/canon.py.
"""
import base64
import json

from genlayer import *

# --- BEGIN glsourcify canon ---
import hashlib as _gs_hashlib
import io as _gs_io
import json as _gs_json
import tokenize as _gs_tokenize

GS_SCHEME = "glsourcify-canon/1"
GS_INVISIBLE = frozenset(
    [chr(c) for c in range(0x200B, 0x2010)] + [chr(c) for c in range(0x202A, 0x202F)]
    + [chr(c) for c in range(0x2060, 0x2065)] + [chr(c) for c in range(0x2066, 0x206A)]
    + ["\u061c", "\u180e", "\u00ad", "\ufeff", "\u2028", "\u2029"])
GS_INTROSPECTION = frozenset([
    "__file__", "__loader__", "__spec__", "__code__", "__traceback__", "inspect", "getsource",
    "getsourcelines", "linecache", "traceback", "_getframe", "f_lineno", "f_code", "co_firstlineno",
    "co_lines", "co_positions", "co_linetable", "co_lnotab", "tb_lineno", "open", "importlib",
    "pkgutil", "get_data"])


def gs_sha256(b):
    return _gs_hashlib.sha256(b).hexdigest()


def gs_kind(code):
    if code[:4] == b"PK\x03\x04":
        return "zip"
    if code[:4] == b"\x00asm":
        return "wasm"
    return "text"


def _gs_js(x):
    return _gs_json.dumps(x, ensure_ascii=True)


def _gs_fwords(s):
    """True if s is an f-string literal (any Python version) containing an introspection word anywhere."""
    i = 0
    while i < len(s) and s[i] not in "'\"":
        i += 1
    if "f" not in s[:i].lower():
        return False
    word = ""
    for ch in s[i:] + " ":
        if ch == "_" or ch.isalnum():
            word += ch
        else:
            if word in GS_INTROSPECTION:
                return True
            word = ""
    return False


def _gs_text(code):
    """-> (canonical document or None, sorted refusal codes, warnings)"""
    refusals = set()
    warnings = set()
    try:
        text = code.decode("utf-8")
    except UnicodeDecodeError:
        return None, ["NOT_UTF8"], []
    if text[:1] == "\ufeff":
        refusals.add("BOM")
    if "\x00" in text:
        refusals.add("NUL")
    text = text.replace("\r\n", "\n")
    if "\r" in text:
        refusals.add("LONE_CR")
    if "\x0c" in text or "\x0b" in text:
        refusals.add("FORMFEED_VT")
    if any(ch in GS_INVISIBLE for ch in text[1:]) or (text[:1] in GS_INVISIBLE and text[:1] != "\ufeff"):
        refusals.add("INVISIBLE")
    if text[:1] != "#":
        refusals.add("NO_PY_HEADER")
    if refusals:
        return None, sorted(refusals), []
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    header = []
    for ln in lines:
        if not ln.startswith("#"):
            break
        header.append(ln)
    # positions -> offsets, for verbatim f-string slices
    starts = [0]
    for ln in text.split("\n"):
        starts.append(starts[-1] + len(ln) + 1)

    def off(pos):
        return starts[pos[0] - 1] + pos[1]

    out = [GS_SCHEME, "kind text", "header " + str(len(header))]
    for ln in header:
        out.append("h " + _gs_js(ln))
    out.append("body")
    try:
        toks = list(_gs_tokenize.generate_tokens(_gs_io.StringIO(text).readline))
    except Exception:
        return None, ["TOKENIZE"], []
    T = _gs_tokenize
    fs_start = getattr(T, "FSTRING_START", -1)
    fs_end = getattr(T, "FSTRING_END", -1)
    skip = (T.COMMENT, T.NL, T.ENCODING, T.ENDMARKER)
    depth = 0
    fs_from = None
    for t in toks:
        tp = t.type
        if tp == T.ERRORTOKEN:
            return None, ["TOKENIZE"], []
        if tp == fs_start:
            if depth == 0:
                fs_from = t.start
            depth += 1
            continue
        if tp == fs_end:
            depth -= 1
            if depth == 0:
                sl = text[off(fs_from):off(t.end)]
                if _gs_fwords(sl):
                    refusals.add("INTROSPECTION")
                out.append("s " + _gs_js(sl))
            continue
        if depth > 0:
            continue
        if tp in skip:
            continue
        if tp == T.NEWLINE:
            out.append("N")
        elif tp == T.INDENT:
            out.append("I")
        elif tp == T.DEDENT:
            out.append("D")
        elif tp == T.NAME:
            if t.string in GS_INTROSPECTION:
                refusals.add("INTROSPECTION")
            if not t.string.isascii():
                warnings.add("NON_ASCII_IDENTIFIER")
            out.append("n " + _gs_js(t.string))
        elif tp == T.NUMBER:
            out.append("u " + _gs_js(t.string))
        elif tp == T.OP:
            out.append("o " + _gs_js(t.string))
        elif tp == T.STRING:
            if _gs_fwords(t.string):
                refusals.add("INTROSPECTION")
            out.append("s " + _gs_js(t.string))
        else:
            return None, ["TOKENIZE"], []
    try:
        compile(text, "<contract>", "exec", dont_inherit=True)
    except Exception:
        refusals.add("SYNTAX")
    if refusals:
        return None, sorted(refusals), sorted(warnings)
    return "\n".join(out) + "\n", [], sorted(warnings)


def _gs_zip(code):
    import zipfile
    try:
        z = zipfile.ZipFile(_gs_io.BytesIO(code))
        infos = z.infolist()
    except Exception:
        return None, ["ZIP_BAD"], []
    refusals = set()
    seen = {}
    for zi in infos:
        if zi.compress_type != zipfile.ZIP_STORED:
            refusals.add("ZIP_COMPRESSED")
            continue
        if zi.filename in seen:
            refusals.add("ZIP_DUPLICATE")
            continue
        try:
            seen[zi.filename] = z.read(zi)
        except Exception:
            refusals.add("ZIP_BAD")
    if refusals:
        return None, sorted(refusals), []
    out = [GS_SCHEME, "kind zip", "entries " + str(len(seen))]
    for name in sorted(seen):
        out.append("f " + _gs_js(name) + " " + gs_sha256(seen[name]))
    return "\n".join(out) + "\n", [], []


def gs_canon(code):
    """bytes -> dict(kind, sha256, canon, canon_sha256, header_sha256, body_sha256, refusals, warnings)"""
    kind = gs_kind(code)
    if kind == "wasm":
        doc, refusals, warnings = None, ["WASM"], []
    elif kind == "zip":
        doc, refusals, warnings = _gs_zip(code)
    else:
        doc, refusals, warnings = _gs_text(code)
    r = {"kind": kind, "sha256": gs_sha256(code), "canon_sha256": None, "header_sha256": None,
         "body_sha256": None, "refusals": refusals, "warnings": warnings}
    if doc is not None:
        r["canon_sha256"] = gs_sha256(doc.encode("utf-8"))
        if kind == "text":
            head, _, body = doc.partition("\nbody\n")
            r["header_sha256"] = gs_sha256(head.encode("utf-8"))
            r["body_sha256"] = gs_sha256(body.encode("utf-8"))
    if kind == "text":
        try:
            t = code.decode("utf-8")
            if any(ch in GS_INVISIBLE for ch in t):
                r["invisible"] = True
        except UnicodeDecodeError:
            pass
    return r, doc


def gs_compare(onchain, claimed):
    """bytes, bytes -> source-match part of the verdict (SPEC.md section 8)."""
    a, _ = gs_canon(onchain)
    b, _ = gs_canon(claimed)
    reasons = []
    if a["sha256"] == b["sha256"]:
        match = "EXACT"
    elif a["canon_sha256"] is not None and a["canon_sha256"] == b["canon_sha256"]:
        match = "EQUIVALENT"
    else:
        match = "NO_MATCH"
        if a["kind"] != b["kind"]:
            reasons.append("KIND_DIFFERS")
        if a["refusals"]:
            reasons.append("REFUSED_ONCHAIN:" + ",".join(a["refusals"]))
        if b["refusals"]:
            reasons.append("REFUSED_CLAIMED:" + ",".join(b["refusals"]))
        if not reasons:
            if a["kind"] == "text":
                if a["header_sha256"] != b["header_sha256"]:
                    reasons.append("HEADER_DIFFERS")
                if a["body_sha256"] != b["body_sha256"]:
                    reasons.append("BODY_DIFFERS")
            else:
                reasons.append("ENTRIES_DIFFER")
    warnings = sorted(set(a["warnings"]) | set(b["warnings"]) | ({"INVISIBLE_ONCHAIN"} if a.get("invisible") else set()))
    return {"source_match": match, "onchain_sha256": a["sha256"], "claimed_sha256": b["sha256"],
            "onchain_kind": a["kind"], "claimed_kind": b["kind"],
            "onchain_canon_sha256": a["canon_sha256"], "claimed_canon_sha256": b["canon_sha256"],
            "reasons": reasons, "warnings": warnings}
# --- END glsourcify canon ---


def gs_fetch(rpc_url: str, address: str) -> list:
    """Inside a non-deterministic block: -> ["OK", code_b64] or ["NOT_FOUND", ""] or ["FETCH_ERROR", ""]."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "gen_getContractCode", "params": [address]}).encode("utf-8")
    try:
        r = gl.nondet.web.post(rpc_url, body=body, headers={"Content-Type": "application/json"})
        doc = json.loads((r.body or b"").decode("utf-8"))
    except Exception:
        return ["FETCH_ERROR", ""]
    if isinstance(doc, dict) and isinstance(doc.get("result"), str):
        return ["OK", doc["result"]]
    msg = str((doc.get("error") or {}).get("message", "")).lower() if isinstance(doc, dict) else ""
    if "not found" in msg or "not deployed" in msg:
        return ["NOT_FOUND", ""]
    return ["FETCH_ERROR", ""]


class SourceRegistry(gl.Contract):
    rpc_url: str
    records: DynArray[str]
    latest: TreeMap[str, str]

    def __init__(self, rpc_url: str):
        self.rpc_url = rpc_url

    @gl.public.write
    def attest(self, address: str, claimed_source: str) -> None:
        claimed = claimed_source.encode("utf-8")
        rpc_url = self.rpc_url

        def run() -> str:
            got = gs_fetch(rpc_url, Address(address).as_hex)  # checksum form: Studio matches case-sensitively
            if got[0] != "OK":
                return json.dumps([got[0], None, None, gs_canon(claimed)[0]["canon_sha256"], []])
            code = base64.b64decode(got[1])
            c = gs_compare(code, claimed)
            return json.dumps([c["source_match"], c["onchain_sha256"], c["onchain_canon_sha256"],
                               c["claimed_canon_sha256"], c["reasons"]])

        agreed = json.loads(gl.eq_principle.strict_eq(run))
        rec = {"n": len(self.records), "address": address.lower(), "source_match": agreed[0],
               "onchain_sha256": agreed[1], "onchain_canon_sha256": agreed[2],
               "claimed_sha256": gs_sha256(claimed), "claimed_canon_sha256": agreed[3], "reasons": agreed[4],
               "by": gl.message.sender_address.as_hex}
        s = json.dumps(rec, sort_keys=True)
        self.records.append(s)
        self.latest[address.lower()] = s

    @gl.public.view
    def count(self) -> int:
        return len(self.records)

    @gl.public.view
    def get(self, i: int) -> str:
        return self.records[i]

    @gl.public.view
    def latest_for(self, address: str) -> str:
        return self.latest.get(address.lower(), "")
