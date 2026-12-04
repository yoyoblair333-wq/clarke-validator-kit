# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
SupportDesk - an example Intelligent Contract for trying preflight
==================================================================

A small help-desk contract with two risky methods and their fixed versions side by side, so
one preflight run shows both a stall and the cure:

    triage(text)            label from a fixed list, strict_eq           expected: agrees
    summary_exact(text)     free-text summary, strict_eq                 expected: stalls
    summary_checked(text)   same summary, validator written in code      expected: agrees
    btc_exact()             raw BTC-USD price in cents, strict_eq        expected: some rotations
    btc_tolerant()          same read, 0.5% tolerance in code            expected: agrees

Each method stores its last result, so the receipts show what the contract would keep.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re

LABELS = ("billing", "technical", "account", "shipping", "other")
PRICE_URL = "https://api.coinbase.com/v2/prices/BTC-USD/spot"
MAX_TEXT = 3000
SUMMARY_WORDS = 40
TOLERANCE_BPS = 50                       # 0.5 %


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def need_text(text: str) -> str:
    t = " ".join(str(text or "").split())
    if not (20 <= len(t) <= MAX_TEXT):
        fail(f"text must be 20-{MAX_TEXT} characters")
    return t


def label_of(s) -> str:
    words = re.sub(r"[^a-z]", " ", str(s).lower()).split()
    hits = [w for w in words if w in LABELS]
    return hits[0] if hits else "invalid"


def cents(amount) -> int:
    m = re.fullmatch(r"(\d{1,9})(?:\.(\d{1,8}))?", str(amount).strip())
    if not m:
        return -1
    frac = (m.group(2) or "") + "00"
    return int(m.group(1)) * 100 + int(frac[:2])


def btc_cents() -> int:
    r = gl.nondet.web.get(PRICE_URL, headers={"User-Agent": "preflight-example/1"})
    if not (200 <= int(r.status) < 300) or not r.body:
        fail("price source unavailable")
    try:
        d = json.loads(r.body.decode("utf-8", "replace"))["data"]
        c = cents(d["amount"])
    except (ValueError, KeyError, TypeError):
        fail("unexpected price payload")
    if c <= 0:
        fail("unexpected price payload")
    return c


def summarise(text: str) -> str:
    out = gl.nondet.exec_prompt(
        f"Summarise the support ticket below in at most {SUMMARY_WORDS} words. Use only facts "
        "stated in it. Reply with the summary text only.\n\nTicket:\n" + text)
    return " ".join(str(out).split())


def summary_ok(summary: str, source: str) -> bool:
    """Deterministic checks a summary must pass: not empty, not too long, no leaked reasoning,
    and no multi-digit number that is not in the source (an invented amount or id)."""
    if not isinstance(summary, str) or "<think" in summary.lower():
        return False
    n = len(summary.split())
    if not (5 <= n <= SUMMARY_WORDS + 10):
        return False
    return set(re.findall(r"\d{2,}", summary)) <= set(re.findall(r"\d{2,}", source))


class SupportDesk(gl.Contract):
    last_label: str
    last_summary: str
    last_price: u256

    def __init__(self):
        self.last_label = ""
        self.last_summary = ""
        self.last_price = u256(0)

    @gl.public.write
    def triage(self, text: str) -> str:
        t = need_text(text)

        def run() -> str:
            out = gl.nondet.exec_prompt(
                "Classify the support ticket below into exactly one category: "
                + ", ".join(LABELS) + '.\nReply as JSON: {"label": "<category>"}.\n\nTicket:\n' + t,
                response_format="json")
            return label_of(out.get("label", "") if isinstance(out, dict) else out)
        self.last_label = gl.eq_principle.strict_eq(run)
        return self.last_label

    @gl.public.write
    def summary_exact(self, text: str) -> str:
        t = need_text(text)

        def run() -> str:
            return summarise(t)
        self.last_summary = gl.eq_principle.strict_eq(run)
        return self.last_summary

    @gl.public.write
    def summary_checked(self, text: str) -> str:
        t = need_text(text)

        def run() -> str:
            return summarise(t)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and summary_ok(res.calldata, t)
        out = gl.vm.run_nondet(run, validator)
        if not summary_ok(out, t):
            fail("accepted summary failed the checks")
        self.last_summary = out
        return out

    @gl.public.write
    def btc_exact(self) -> int:
        c = gl.eq_principle.strict_eq(btc_cents)
        self.last_price = u256(c)
        return c

    @gl.public.write
    def btc_tolerant(self) -> int:
        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return) or not isinstance(res.calldata, int):
                return False
            mine = btc_cents()
            return abs(res.calldata - mine) * 10000 <= mine * TOLERANCE_BPS
        c = gl.vm.run_nondet(btc_cents, validator)
        self.last_price = u256(c)
        return c

    @gl.public.view
    def state(self) -> dict:
        return {"label": self.last_label, "summary": self.last_summary,
                "price_cents": int(self.last_price)}
