# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
EqBench - the same nondeterministic tasks under every equivalence principle the SDK offers
==========================================================================================

Four tasks, each callable under several principles (the `principle` argument):

    price(principle)                 numeric web read: BTC-USD spot from Coinbase, in cents
    classify(text, principle)        categorical LLM label for a support message
    summarize(text, principle)       free-text LLM summary (<= 40 words)
    extract(text, principle)         notice period in days + a verbatim supporting quote

Principles (GenVM v0.2.16 Python SDK, genlayer/gl/eq_principle.py and gl/vm.py):

    strict            gl.eq_principle.strict_eq(fn)            validator re-runs fn, result must be ==
    strict_canonical  strict_eq on a coarsened value           (price: 3 significant figures;
                                                                extract: the day count only)
    custom            gl.vm.run_nondet(leader, validator)      validator is ordinary code
                                                               (price: 0.5% tolerance; summary: checks
                                                                the leader's text, no LLM; extract:
                                                                same day count + quote is verbatim)
    comparative       gl.eq_principle.prompt_comparative(fn, principle=...)
    noncomparative    gl.eq_principle.prompt_non_comparative(fn, task=..., criteria=...)

Every method only returns its result (nothing but a run counter is stored), so the receipt's
leader result is the measured output. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re

PRICE_URL = "https://api.coinbase.com/v2/prices/BTC-USD/spot"
LABELS = ("billing", "technical", "account", "shipping", "other")
MAX_TEXT = 4000
SUMMARY_WORDS = 40
TOLERANCE_BPS = 50                       # 0.5 %

P_PRICE = ("strict", "strict_canonical", "custom", "comparative", "noncomparative")
P_CLASSIFY = ("strict", "comparative", "noncomparative")
P_SUMMARY = ("strict", "custom", "comparative", "noncomparative")
P_EXTRACT = ("strict", "strict_canonical", "custom", "comparative", "noncomparative")


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def need(principle: str, allowed: tuple) -> str:
    p = str(principle or "").strip().lower()
    if p not in allowed:
        fail("principle must be one of " + ", ".join(allowed))
    return p


def need_text(text: str) -> str:
    t = " ".join(str(text or "").split())
    if not (20 <= len(t) <= MAX_TEXT):
        fail(f"text must be 20-{MAX_TEXT} characters")
    return t


def norm(s: str) -> str:
    """Whitespace- and quote-normalised text for the verbatim check."""
    s = str(s or "")
    for a, b in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    return " ".join(s.split()).strip().lower()


# ------------------------------------------------------------------ deterministic helpers

def cents(amount) -> int:
    """Decimal text "91234.5" -> 9123450. No floats."""
    m = re.fullmatch(r"(\d{1,9})(?:\.(\d{1,8}))?", str(amount).strip())
    if not m:
        return -1
    frac = (m.group(2) or "") + "00"
    return int(m.group(1)) * 100 + int(frac[:2])


def sig3(c: int) -> int:
    """Round cents to 3 significant figures, half up, integers only."""
    if c <= 0:
        return c
    d = 10 ** max(len(str(c)) - 3, 0)
    return (c + d // 2) // d * d


def first_int(s) -> int:
    m = re.search(r"-?\d[\d,]*", str(s))
    return int(m.group(0).replace(",", "")) if m else -1


def label_of(s) -> str:
    t = re.sub(r"[^a-z]", " ", str(s).lower()).split()
    hits = [w for w in t if w in LABELS]
    return hits[0] if hits else "invalid"


def words(s) -> list:
    return str(s).split()


# ------------------------------------------------------------------ nondeterministic reads

def price_body() -> str:
    r = gl.nondet.web.get(PRICE_URL, headers={"User-Agent": "eqbench/1"})
    if not (200 <= int(r.status) < 300) or not r.body or len(r.body) > 20000:
        fail("price source unavailable")
    return r.body.decode("utf-8", "replace")


def price_cents() -> int:
    try:
        d = json.loads(price_body())["data"]
        if d.get("base") != "BTC" or d.get("currency") != "USD":
            fail("unexpected price payload")
        c = cents(d["amount"])
    except (ValueError, KeyError, TypeError):
        fail("unexpected price payload")
    if c <= 0:
        fail("unexpected price payload")
    return c


def classify_prompt(text: str) -> str:
    return ("Classify the customer message below into exactly one category: "
            + ", ".join(LABELS) + ".\n"
            'Reply as JSON: {"label": "<category>"}.\n\nMessage:\n' + text)


def llm_label(text: str) -> str:
    out = gl.nondet.exec_prompt(classify_prompt(text), response_format="json")
    return label_of(out.get("label", "") if isinstance(out, dict) else out)


def summary_prompt(text: str) -> str:
    return (f"Summarise the passage below in at most {SUMMARY_WORDS} words. Use only facts stated in "
            "it. Reply with the summary text only.\n\nPassage:\n" + text)


def llm_summary(text: str) -> str:
    return " ".join(str(gl.nondet.exec_prompt(summary_prompt(text))).split())


def extract_prompt(text: str) -> str:
    return ("From the contract text below, find the notice period (in days) a party must give to "
            "terminate. Copy the one sentence that states it, exactly as written.\n"
            'Reply as JSON: {"days": <integer>, "quote": "<exact sentence>"}.\n\nText:\n' + text)


def llm_extract(text: str) -> dict:
    out = gl.nondet.exec_prompt(extract_prompt(text), response_format="json")
    if not isinstance(out, dict):
        return {"days": -1, "quote": ""}
    return {"days": first_int(out.get("days", "")), "quote": " ".join(str(out.get("quote", "")).split())}


def quote_ok(res, text: str) -> bool:
    """Leader's quote must occur verbatim (whitespace/quote-mark normalised) in the source and
    must contain the day count it claims."""
    if not isinstance(res, dict) or not isinstance(res.get("days"), int) or res["days"] <= 0:
        return False
    q = norm(res.get("quote", ""))
    return len(q) >= 10 and q in norm(text) and str(res["days"]) in q


class EqBench(gl.Contract):
    runs: u256

    def __init__(self):
        self.runs = u256(0)

    def _tick(self):
        self.runs = u256(int(self.runs) + 1)

    # ------------------------------------------------------------- numeric web read
    @gl.public.write
    def price(self, principle: str) -> int:
        p = need(principle, P_PRICE)
        self._tick()
        if p == "strict":
            return gl.eq_principle.strict_eq(price_cents)
        if p == "strict_canonical":
            def coarse() -> int:
                return sig3(price_cents())
            return gl.eq_principle.strict_eq(coarse)
        if p == "custom":
            def validator(res) -> bool:
                if not isinstance(res, gl.vm.Return) or not isinstance(res.calldata, int):
                    return False
                mine = price_cents()
                return abs(res.calldata - mine) * 10000 <= mine * TOLERANCE_BPS
            return gl.vm.run_nondet(price_cents, validator)
        if p == "comparative":
            return gl.eq_principle.prompt_comparative(
                price_cents, principle="The two numbers are BTC prices in US cents. They are "
                "equivalent if they differ by at most 0.5% of the larger one.")
        out = gl.eq_principle.prompt_non_comparative(
            price_body,
            task="The input is a JSON price quote. Reply with the BTC price in US dollars as a plain "
                 "number with two decimals and nothing else.",
            criteria="The output is a single number. It must be within 0.5% of the amount in the "
                     "input (the input is a later quote, so small differences are expected).")
        return cents(str(out).strip().replace("$", "").replace(",", ""))

    # ------------------------------------------------------------- categorical LLM
    @gl.public.write
    def classify(self, text: str, principle: str) -> str:
        p, t = need(principle, P_CLASSIFY), need_text(text)
        self._tick()

        def run() -> str:
            return llm_label(t)

        def source() -> str:
            return t
        if p == "strict":
            return gl.eq_principle.strict_eq(run)
        if p == "comparative":
            return gl.eq_principle.prompt_comparative(
                run, principle="Both answers name the same category.")
        out = gl.eq_principle.prompt_non_comparative(
            source,
            task="Classify the customer message into exactly one category: " + ", ".join(LABELS)
                 + ". Reply with the category word only.",
            criteria="The output is exactly one of: " + ", ".join(LABELS)
                     + ", and it is a reasonable category for the message.")
        return label_of(out)

    # ------------------------------------------------------------- free-text LLM
    @gl.public.write
    def summarize(self, text: str, principle: str) -> str:
        p, t = need(principle, P_SUMMARY), need_text(text)
        self._tick()

        def run() -> str:
            return llm_summary(t)

        def source() -> str:
            return t
        if p == "strict":
            return gl.eq_principle.strict_eq(run)
        if p == "custom":
            src_nums = set(re.findall(r"\d+", t))

            def validator(res) -> bool:          # checks the leader's text; no LLM call
                if not isinstance(res, gl.vm.Return) or not isinstance(res.calldata, str):
                    return False
                s = res.calldata
                return (5 <= len(words(s)) <= SUMMARY_WORDS + 10
                        and set(re.findall(r"\d+", s)) <= src_nums)
            return gl.vm.run_nondet(run, validator)
        if p == "comparative":
            return gl.eq_principle.prompt_comparative(
                run,
                principle="Both summaries state the same main facts and neither adds a fact the "
                          "other contradicts. Wording, order and length may differ.")
        out = gl.eq_principle.prompt_non_comparative(
            source,
            task=f"Summarise the input in at most {SUMMARY_WORDS} words using only facts it states.",
            criteria=f"The summary is at most {SUMMARY_WORDS + 10} words, is accurate, covers the "
                     "main point, and adds no fact absent from the input.")
        return " ".join(str(out).split())

    # ------------------------------------------------------------- extraction + quote
    @gl.public.write
    def extract(self, text: str, principle: str) -> dict:
        p, t = need(principle, P_EXTRACT), need_text(text)
        self._tick()

        def run() -> dict:
            return llm_extract(t)

        def source() -> str:
            return t
        if p == "strict":
            return gl.eq_principle.strict_eq(run)
        if p == "strict_canonical":
            def canon() -> dict:
                r = llm_extract(t)
                return {"days": r["days"] if quote_ok(r, t) else -1}
            return gl.eq_principle.strict_eq(canon)
        if p == "custom":
            def validator(res) -> bool:
                if not isinstance(res, gl.vm.Return) or not quote_ok(res.calldata, t):
                    return False
                return llm_extract(t)["days"] == res.calldata["days"]
            return gl.vm.run_nondet(run, validator)
        if p == "comparative":
            return gl.eq_principle.prompt_comparative(
                run,
                principle="Both answers give the same number of days. The quoted sentence may differ.")
        out = gl.eq_principle.prompt_non_comparative(
            source,
            task='Find the notice period in days required to terminate, and copy the sentence that '
                 'states it exactly. Reply as: <days> | <exact sentence>',
            criteria="The day count is correct for the input, and the sentence after | appears "
                     "verbatim in the input and states that notice period.")
        s = str(out)
        days, _, quote = s.partition("|")
        return {"days": first_int(days), "quote": " ".join(quote.split())}

    @gl.public.view
    def run_count(self) -> int:
        return int(self.runs)
