# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
IndependenceCanary - did each validator really redo the non-deterministic work?
================================================================================

    probe(mode, url, nonce, rate) -> {"ok", "d", "llm"}

The work: fetch `url` (a content-addressed page, e.g. raw.githubusercontent.com at a pinned
commit), then compute values that exist only for someone holding the page body:

    digest  = H("iex/digest"  | nonce | body)[:32]   the value the leader proposes
    canary  = H("iex/canary"  | nonce | body)[0] < rate
    decoy   = H("iex/decoy"   | nonce | body)[:32]   what the leader proposes instead, on a canary
    code    = H("iex/code"    | nonce | body)         an access code the model must copy (mode webllm)
    witness = H("iex/witness" | nonce | body)[:16]    printed by validators only

A blind canary. On a canary the leader function proposes the decoy instead of the digest. Both
are uniformly random hex strings, and whether a transaction is a canary depends on the page body,
so nobody can tell a canary from a control without doing the fetch. An honest validator
recomputes the digest from its own fetch, sees the mismatch and votes disagree; a validator that
votes agree without doing the work agrees with a decoy. Controls (no decoy) check that honest
validators agree when they should. The operator who sends the probe knows the body, so it knows
the label in advance; anyone else can recompute it afterwards from the public, immutable page.

Two side channels are written for audit only; the vote never depends on them:
  * the validator prints `IEX1 w=<witness> ...` (needs the body; not in the leader's output);
  * in mode `webllm` each validator asks its own model to copy `code`, so its receipt carries
    a model bill and the vote also needs a correct copy.

Nothing but a counter is stored, so the receipt's leader result is the measured output.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib

MODES = ("web", "webllm")
URL_PREFIX = "https://raw.githubusercontent.com/"
MAX_URL = 300
MAX_BODY = 262144
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def iex_h(tag: str, nonce: str, body: bytes) -> str:
    return hashlib.sha256(tag.encode("utf-8") + b"\x00" + nonce.encode("utf-8") + b"\x00" + body).hexdigest()


def iex_digest(nonce: str, body: bytes) -> str:
    return iex_h("iex/digest", nonce, body)[:32]


def iex_decoy(nonce: str, body: bytes) -> str:
    return iex_h("iex/decoy", nonce, body)[:32]


def iex_is_canary(nonce: str, body: bytes, rate: int) -> bool:
    return int(iex_h("iex/canary", nonce, body)[:2], 16) < rate


def iex_code(nonce: str, body: bytes) -> str:
    h = bytes.fromhex(iex_h("iex/code", nonce, body))
    c = "".join(CODE_ALPHABET[b % 32] for b in h[:8])
    return c[:4] + "-" + c[4:]


def iex_witness(nonce: str, body: bytes) -> str:
    return iex_h("iex/witness", nonce, body)[:16]


def iex_prompt(code: str) -> str:
    return ("This is a connectivity check. Copy the access code below exactly, character for character.\n"
            "Access code: " + code + "\n"
            'Reply with JSON only: {"code": "<the access code>"}')


def iex_code_of(out) -> str:
    if isinstance(out, dict):
        out = out.get("code")
    if not isinstance(out, str):
        return ""
    return out.strip().upper()


def iex_fetch(url: str) -> bytes:
    """The page body, or b"" if the fetch failed or did not answer 2xx."""
    try:
        r = gl.nondet.web.get(url)
        if not 200 <= int(r.status) < 300:
            return b""
        return bytes(r.body or b"")[:MAX_BODY]
    except Exception:
        return b""


def iex_ask(code: str) -> bool:
    try:
        return iex_code_of(gl.nondet.exec_prompt(iex_prompt(code), response_format="json")) == code
    except Exception:
        return False


class IndependenceCanary(gl.Contract):
    probes: u256

    def __init__(self):
        self.probes = u256(0)

    @gl.public.view
    def probe_count(self) -> int:
        return int(self.probes)

    @gl.public.write
    def probe(self, mode: str, url: str, nonce: str, rate: int) -> dict:
        if mode not in MODES:
            _fail("mode must be web or webllm")
        if not isinstance(url, str) or not url.startswith(URL_PREFIX) or len(url) > MAX_URL:
            _fail("url must be a raw.githubusercontent.com address")
        if not isinstance(nonce, str) or not 8 <= len(nonce) <= 80:
            _fail("nonce must be 8-80 characters")
        if not isinstance(rate, int) or not 0 <= rate <= 256:
            _fail("rate must be 0-256 (canaries per 256)")
        self.probes = u256(int(self.probes) + 1)

        def leader() -> dict:
            body = iex_fetch(url)
            if not body:
                return {"ok": False, "d": "", "llm": False}
            d = iex_digest(nonce, body)
            if iex_is_canary(nonce, body, rate):
                d = iex_decoy(nonce, body)
            llm = iex_ask(iex_code(nonce, body)) if mode == "webllm" else False
            return {"ok": True, "d": d, "llm": llm}

        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return):
                return False
            lead = res.calldata if isinstance(res.calldata, dict) else {}
            body = iex_fetch(url)
            if not body:
                print("IEX1 w=none")
                return not lead.get("ok")
            llm_ok = iex_ask(iex_code(nonce, body)) if mode == "webllm" else True
            match = bool(lead.get("ok")) and lead.get("d") == iex_digest(nonce, body)
            print("IEX1 w=" + iex_witness(nonce, body) + " m=" + ("1" if match else "0")
                  + " l=" + ("1" if llm_ok else "0"))
            return match and llm_ok

        return gl.vm.run_nondet_unsafe(leader, validator)
