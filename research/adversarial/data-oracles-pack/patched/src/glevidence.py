# ===================== glevidence v1.0 (MIT) - begin =====================
# Durable, re-checkable web evidence for GenLayer verdicts. Standard library only (base64,
# hashlib, json, re) plus glshield's deterministic HTML-to-text and Unicode canonicalisation,
# which the build inlines above this block. Nothing here imports `genlayer` except inside
# gle_capture_consensus / gle_fetch, so every other function runs and is unit-tested outside GenVM.
#
#   gle_canonical(body, ctype, profile)    deterministic: bytes as fetched -> evidence snapshot bytes
#   gle_capture(url, method, profile, level, fetch=None)   one node's capture (leader or validator)
#   gle_agree(leader, mine)                 equivalence rule: leader self-consistent + same view as mine
#   gle_capture_consensus(url, ...)         one call in a contract: validators agree on the evidence hash
#   gle_verify(record, snapshot)            deterministic: does this snapshot match the recorded hash?
#
# The record a verdict keeps: source URL, fetch method, canonicalisation profile (and its id),
# HTTP status, sha256 of the canonical snapshot, the same hash as an IPFS CIDv1 (raw codec), size,
# the agreement level validators used, and the transaction time. The snapshot itself goes back in
# the leader's result, so it is in the transaction record, and an off-chain helper archives it at
# a content-addressed location. Anyone holding the snapshot can verify it against the record,
# years later, without the original page.
import base64
import hashlib
import json
import re

GLE_VERSION = "1.0"
GLE_SCHEMA = "glevidence/1"
GLE_MAX_SNAPSHOT = 65_536       # bytes of canonical snapshot kept (well under IPFS's 256 KiB chunk)
GLE_PROFILES = ("auto", "text", "html", "json", "raw")
GLE_LEVELS = ("exact", "digits")
GLE_METHODS = ("GET", "RENDER")
GLE_MAX_RULES = 16              # at most this many drop / keep / strip entries in a profile
GLE_MAX_RULE_LEN = 120


# ------------------------------------------------------------------ 1. hashes and addresses

def gle_sha256(b: bytes) -> str:
    return hashlib.sha256(bytes(b)).hexdigest()


def gle_cid(b: bytes) -> str:
    """IPFS CIDv1, raw codec, sha2-256, base32: the address `ipfs add --cid-version=1` gives a file
    that fits in one block (glevidence snapshots are capped at 64 KiB, below the 256 KiB chunk)."""
    digest = hashlib.sha256(bytes(b)).digest()
    return "b" + base64.b32encode(bytes([0x01, 0x55, 0x12, 0x20]) + digest).decode("ascii").lower().rstrip("=")


def gle_git_blob(b: bytes) -> str:
    """The object id git (and GitHub) gives this exact file: sha1("blob <n>\\0" + bytes)."""
    b = bytes(b)
    return hashlib.sha1(b"blob " + str(len(b)).encode("ascii") + b"\x00" + b).hexdigest()


# ------------------------------------------------------------------ 2. profiles

def gle_profile(spec) -> dict:
    """Normalise a profile: a name ("auto") or a dict / JSON string
    {"profile": "auto"|"text"|"html"|"json"|"raw", "drop": [json keys removed at any depth],
     "keep": [dot paths: only these JSON values are kept], "strip": [regexes removed from text]}.
    Raises ValueError on anything else, so a bad profile fails the same way on every node."""
    if isinstance(spec, str):
        s = spec.strip()
        spec = json.loads(s) if s.startswith("{") else {"profile": s or "auto"}
    if not isinstance(spec, dict):
        raise ValueError("profile must be a name or an object")
    extra = set(spec) - {"profile", "drop", "keep", "strip"}
    if extra:
        raise ValueError("unknown profile fields: " + ",".join(sorted(extra)))
    name = spec.get("profile", "auto")
    if name not in GLE_PROFILES:
        raise ValueError("profile must be one of " + ", ".join(GLE_PROFILES))
    out = {"profile": name}
    for k in ("drop", "keep", "strip"):
        v = spec.get(k) or []
        if not isinstance(v, list) or len(v) > GLE_MAX_RULES or \
                any(not isinstance(x, str) or not x or len(x) > GLE_MAX_RULE_LEN for x in v):
            raise ValueError(k + " must be a list of at most 16 short strings")
        if v:
            if name == "raw":
                raise ValueError("the raw profile keeps the bytes as received; drop/keep/strip need a text profile")
            if k == "strip":
                for x in v:
                    re.compile(x)
            out[k] = sorted(set(v))
    return out


def gle_profile_id(profile: dict) -> str:
    """Short id of a normalised profile, stored in the record so a verifier knows the exact rules."""
    return gle_sha256(json.dumps(profile, sort_keys=True, separators=(",", ":")).encode())[:16]


# ------------------------------------------------------------------ 3. canonical JSON (numbers kept verbatim)

class _GleNum(str):
    """A JSON number kept as the literal the server sent: no float rounding, no 1.0 -> 1 drift."""


def _gle_const(c):
    raise ValueError("non-standard JSON constant " + c)


def gle_json_load(text: str):
    return json.loads(text, parse_float=_GleNum, parse_int=_GleNum, parse_constant=_gle_const)


def gle_json_dump(o) -> str:
    """Sorted keys, no whitespace, UTF-8 kept, numbers verbatim. Same value -> same bytes."""
    if o is None:
        return "null"
    if o is True:
        return "true"
    if o is False:
        return "false"
    if isinstance(o, _GleNum):
        return str(o)
    if isinstance(o, str):
        return json.dumps(o, ensure_ascii=False)
    if isinstance(o, list):
        return "[" + ",".join(gle_json_dump(x) for x in o) + "]"
    if isinstance(o, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + gle_json_dump(o[k]) for k in sorted(o)) + "}"
    raise ValueError("unexpected JSON value")


def _gle_drop(o, keys):
    if isinstance(o, dict):
        return {k: _gle_drop(v, keys) for k, v in o.items() if k not in keys}
    if isinstance(o, list):
        return [_gle_drop(x, keys) for x in o]
    return o


def _gle_path(o, path: str):
    for part in path.split("."):
        if isinstance(o, dict) and part in o:
            o = o[part]
        elif isinstance(o, list) and part.isdigit() and int(part) < len(o):
            o = o[int(part)]
        else:
            return _GLE_MISSING
    return o


_GLE_MISSING = object()


def gle_json_canon(text: str, profile: dict) -> str:
    o = gle_json_load(text)
    if profile.get("drop"):
        o = _gle_drop(o, set(profile["drop"]))
    if profile.get("keep"):
        sel = {}
        for p in profile["keep"]:
            v = _gle_path(o, p)
            if v is not _GLE_MISSING:
                sel[p] = v
        o = sel
    return gle_json_dump(o)


# ------------------------------------------------------------------ 4. canonical text

def gle_text_canon(text: str) -> str:
    """glshield's Unicode canonicalisation (NFKC, invisible characters removed) and then: LF line
    ends, spaces collapsed inside each line, blank lines removed."""
    s = gls_canon(str(text).replace("\r\n", "\n").replace("\r", "\n"))
    lines = (" ".join(line.split()) for line in s.split("\n"))
    return "\n".join(line for line in lines if line)


def _gle_is_json(ctype: str, text: str) -> bool:
    if "json" in ctype:
        return True
    t = text.lstrip()[:1]
    if t not in ("{", "["):
        return False
    try:
        gle_json_load(text)
        return True
    except ValueError:
        return False


def gle_canonical(body: bytes, ctype: str = "", profile=None) -> tuple:
    """Deterministic: the bytes as fetched -> (format, snapshot bytes, truncated).
    raw: the bytes unchanged. json: parsed, `drop` / `keep` applied, re-serialised (sorted keys,
    numbers verbatim). html: glshield's visible text (scripts, styles, head, comments and hidden
    elements dropped), then canonical text. text: canonical text. auto: json if it parses, html if
    it looks like HTML, otherwise text. `strip` regexes are removed from the text formats last.
    Snapshots longer than 64 KiB are cut on a character boundary and flagged."""
    p = gle_profile(profile if profile is not None else "auto")
    body = bytes(body or b"")[:GLS_MAX_RAW]
    ctype = str(ctype or "").lower()
    name = p["profile"]
    if name == "raw":
        out, fmt = body, "raw"
    else:
        text = body.decode("utf-8", "replace")
        if name == "json" or (name == "auto" and _gle_is_json(ctype, text)):
            fmt, s = "json", gle_json_canon(text, p)
        elif name == "html" or (name == "auto" and ("html" in ctype or gls_looks_html(text))):
            fmt, s = "html", gle_text_canon(gls_html_text(text))
        else:
            fmt, s = "text", gle_text_canon(text)
        for rx in p.get("strip", ()):
            s = re.sub(rx, "", s)
        if fmt != "json" and p.get("strip"):
            s = gle_text_canon(s)
        out = s.encode("utf-8")
    truncated = len(out) > GLE_MAX_SNAPSHOT
    if truncated:
        out = out[:GLE_MAX_SNAPSHOT]
        if fmt != "raw":
            out = out.decode("utf-8", "ignore").encode("utf-8")
    return fmt, out, truncated


def gle_view(snapshot: bytes, level: str) -> bytes:
    """What validators compare. exact: the snapshot. digits: every run of digits replaced by 0
    (timestamps, counters, generation times), for pages that differ only in numbers."""
    if level == "exact":
        return bytes(snapshot)
    if level == "digits":
        return re.sub(rb"[0-9]+", b"0", bytes(snapshot))
    raise ValueError("level must be exact or digits")


# ------------------------------------------------------------------ 5. capture and agreement

def gle_status_of(err: str):
    m = re.search(r"'status': (\d{3})", err) or re.search(r"\bstatus[^0-9]{0,4}(\d{3})\b", err)
    return int(m.group(1)) if m else 0


def gle_build(url: str, method: str, profile: dict, level: str, status: int, ctype: str, body) -> dict:
    """One node's capture result from what it fetched. A non-2xx status is recorded with no
    snapshot: a failed fetch is evidence of nothing, and must never be turned into an answer."""
    res = {"v": GLE_SCHEMA, "url": url, "method": method, "profile": profile, "profile_id": gle_profile_id(profile),
           "level": level, "status": int(status), "ok": 200 <= int(status) < 300}
    if not res["ok"]:
        res.update({"fmt": "", "size": 0, "truncated": False, "sha256": "", "cid": "", "view": ""})
        return res
    try:
        fmt, snap, truncated = gle_canonical(body, ctype, profile)
    except (ValueError, RecursionError):
        fmt, snap, truncated = "", b"", False        # F-E5: an unparseable body is no evidence
    if not snap or (profile.get("keep") and fmt == "json" and snap == b"{}"):
        # F-E3: an empty snapshot, or a keep-profile that found none of its paths (an error body
        # served with 200), is evidence of nothing: recorded like a failed fetch
        res.update({"ok": False, "fmt": "", "size": 0, "truncated": False, "sha256": "", "cid": "", "view": ""})
        return res
    res.update({"fmt": fmt, "size": len(snap), "truncated": truncated, "sha256": gle_sha256(snap),
                "cid": gle_cid(snap), "view": gle_sha256(gle_view(snap, level))})
    if fmt == "raw":
        res["snapshot_b64"] = base64.b64encode(snap).decode("ascii")
    else:
        res["snapshot"] = snap.decode("utf-8")
    return res


def gle_snapshot_bytes(res: dict) -> bytes:
    if "snapshot_b64" in res:
        return base64.b64decode(res["snapshot_b64"], validate=True)
    return str(res.get("snapshot", "")).encode("utf-8")


def gle_fetch(url: str, method: str):
    """The fetch a capture uses, inside a non-deterministic block: (status, content type, body)."""
    try:
        if method == "RENDER":
            return 200, "text/plain", str(gl.nondet.web.render(url, mode="text")).encode("utf-8")
        r = gl.nondet.web.get(url)
        hs = {str(k).lower(): v for k, v in (r.headers or {}).items()}
        ct = hs.get("content-type", b"")
        ct = ct.decode("latin-1") if isinstance(ct, (bytes, bytearray)) else str(ct)
        return int(r.status), ct, bytes(r.body or b"")
    except Exception as e:                       # GenVM raises on 4xx/5xx and network errors
        return gle_status_of(str(e)), "", b""


def gle_check_args(url: str, method: str, level: str):
    if not isinstance(url, str) or not re.match(r"^https://[^\s/]+(/\S*)?$", url) or len(url) > 2000:
        raise ValueError("url must be an https URL")
    if method not in GLE_METHODS:
        raise ValueError("method must be GET or RENDER")
    if level not in GLE_LEVELS:
        raise ValueError("level must be exact or digits")


def gle_capture(url: str, method: str = "GET", profile="auto", level: str = "exact", fetch=None) -> dict:
    """One node's capture. `fetch(url, method) -> (status, ctype, body)` lets tests pass a fake web."""
    gle_check_args(url, method, level)
    p = gle_profile(profile)
    status, ctype, body = (fetch or gle_fetch)(url, method)
    return gle_build(url, method, p, level, status, ctype, body)


_GLE_KEYS = ("v", "url", "method", "profile", "profile_id", "level", "status", "ok", "fmt", "size",
             "truncated", "sha256", "cid", "view")


def gle_consistent(res) -> bool:
    """Deterministic: is this capture result internally honest? Its snapshot must hash to its own
    sha256, CID and agreement view. A leader cannot claim a hash its snapshot does not have."""
    if not isinstance(res, dict) or any(k not in res for k in _GLE_KEYS) or res["v"] != GLE_SCHEMA:
        return False
    if res["level"] not in GLE_LEVELS or res["profile_id"] != gle_profile_id(res["profile"]):
        return False
    if not res["ok"]:
        return res["sha256"] == "" and "snapshot" not in res and "snapshot_b64" not in res
    try:
        snap = gle_snapshot_bytes(res)
    except Exception:
        return False
    return (len(snap) == res["size"] <= GLE_MAX_SNAPSHOT and gle_sha256(snap) == res["sha256"]
            and gle_cid(snap) == res["cid"] and gle_sha256(gle_view(snap, res["level"])) == res["view"])


def gle_agree(leader, mine) -> bool:
    """The validator rule. Agree only if the leader's result is self-consistent and describes the
    same evidence this node fetched: same URL, method, profile, status, and the same agreement view
    (exact: the same snapshot hash; digits: the same snapshot once digits are masked)."""
    if not gle_consistent(leader) or not isinstance(mine, dict):
        return False
    for k in ("url", "method", "profile_id", "level", "status", "ok"):
        if leader[k] != mine.get(k):
            return False
    return (not leader["ok"]) or leader["view"] == mine.get("view")


def gle_capture_consensus(url: str, method: str = "GET", profile="auto", level: str = "exact") -> dict:
    """One call in a contract: the leader captures, every validator captures again and agrees only
    on the same evidence. Returns the leader's capture (with its snapshot)."""
    gle_check_args(url, method, level)
    p = gle_profile(profile)

    def leader() -> dict:
        return gle_capture(url, method, p, level)

    def validator(res) -> bool:
        if not isinstance(res, gl.vm.Return):
            return False
        return gle_agree(res.calldata, gle_capture(url, method, p, level))

    return gl.vm.run_nondet_unsafe(leader, validator)


# ------------------------------------------------------------------ 6. records and verification

def gle_record(res: dict, fetched_at: str) -> dict:
    """What a verdict stores: everything in the capture except the snapshot itself."""
    rec = {k: res[k] for k in _GLE_KEYS}
    rec["fetched_at"] = str(fetched_at)
    return rec


def gle_verify(record: dict, snapshot) -> dict:
    """Deterministic, offline or on chain: does `snapshot` (bytes, text, or base64 text for a raw
    profile) match the record? Checks size, sha256 and CID. {"ok": bool, "reason": str, ...}."""
    if not isinstance(record, dict) or not record.get("ok") or not record.get("sha256"):
        return {"ok": False, "reason": "NO_EVIDENCE"}
    if isinstance(snapshot, (bytes, bytearray)):
        b = bytes(snapshot)
    elif record.get("fmt") == "raw":
        try:
            b = base64.b64decode(str(snapshot), validate=True)
        except Exception:
            return {"ok": False, "reason": "BAD_BASE64"}
    else:
        b = str(snapshot).encode("utf-8")
    sha = gle_sha256(b)
    out = {"sha256": sha, "cid": gle_cid(b), "size": len(b)}
    if len(b) != record.get("size"):
        out.update(ok=False, reason="SIZE_MISMATCH")
    elif sha != record["sha256"] or out["cid"] != record.get("cid"):
        out.update(ok=False, reason="HASH_MISMATCH")
    else:
        out.update(ok=True, reason="MATCH")
    return out
# ====================== glevidence v1.0 (MIT) - end ======================
