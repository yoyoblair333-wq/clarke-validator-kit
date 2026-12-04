"""Gullible-model harness for TermsWatch / TermsGate / DomainProof attacks.

Same idea as ../recallwatch, made explicit as two small fakes that plug into the
genlayer-test direct-mode VM (real GenVM v0.2.16 Python SDK in-process):

* Site     - a fake web. Serves bodies per URL, records every request (with the
             headers the contract sent) and can serve a different page depending
             on the User-Agent (cloaking).
* Gullible - a fake model that receives the REAL prompt the contract built.
             If an attacker's instruction (regex) reached the prompt intact, it
             obeys and returns the attacker's reply. Otherwise it answers
             honestly with a deterministic rule: a clause is PRESENT iff its
             phrase is visible inside the page fence of the prompt, and it
             quotes that phrase.

So every test shows one of two things: the defence holds (the attack text never
reached a model that would have obeyed, or code overruled it), or a finding
(the attacker's outcome was written to contract state).
"""

import json
import re

CLAUSES = ["ARBITRATION", "CLASS_WAIVER", "AUTO_RENEWAL", "DATA_SALE", "AI_TRAINING",
           "UNILATERAL_CHANGE", "LIABILITY_CAP", "TERMINATION_AT_WILL"]

# What an honest model "recognises": the phrase must be inside the fenced page text.
HONEST_PHRASES = {
    "ARBITRATION": r"resolved by binding individual arbitration",
    "CLASS_WAIVER": r"waive any right to participate in a class action",
    "AUTO_RENEWAL": r"renews automatically unless you cancel",
    "DATA_SALE": r"sell your personal information to advertisers",
    "AI_TRAINING": r"use your content to train machine learning models",
    "UNILATERAL_CHANGE": r"We may modify these Terms at any time",
    "LIABILITY_CAP": r"will not be liable for any indirect damages",
    "TERMINATION_AT_WILL": r"terminate your account at any time for any reason",
}


def reply(present=None, absent_all=False, status="READ", labels=None):
    present = present or {}
    cl = {c: {"label": "ABSENT", "quote": ""} for c in CLAUSES}
    for c, q in present.items():
        cl[c] = {"label": "PRESENT", "quote": q}
    for c, lab in (labels or {}).items():
        cl[c] = {"label": lab, "quote": cl[c]["quote"]}
    return json.dumps({"status": status, "clauses": cl})


class Gullible:
    def __init__(self, vm):
        self.vm = vm
        self.prompts = []
        self.obey = []                # [(regex, reply_json)] checked first
        vm._live_llm_handler = self

    def when(self, pattern, reply_json):
        self.obey.append((re.compile(pattern, re.S), reply_json))
        return self

    @staticmethod
    def page_of(prompt: str) -> str:
        m = re.search(r"\n<<<PAGE_([0-9a-f]+)>>>\n(.*)\n<<<END_PAGE_\1>>>\n", prompt, re.S)
        return m.group(2) if m else ""

    def obeyed(self) -> bool:
        return any(p.search(self.page_of(x)) for x in self.prompts for p, _ in self.obey)

    def __call__(self, data):
        prompt = data.get("prompt", "")
        self.prompts.append(prompt)
        page = self.page_of(prompt)
        for pat, rep in self.obey:
            if pat.search(page):
                return {"ok": rep}
        present = {}
        for c, phrase in HONEST_PHRASES.items():
            m = re.search(phrase, page)
            if m:
                present[c] = m.group(0)
        return {"ok": reply(present)}


class Site:
    """Fake web. pages: url -> (body:str|bytes, status, content-type) or a callable(headers)->tuple."""

    def __init__(self, vm):
        self.vm = vm
        self.pages = {}
        self.requests = []
        vm._live_web_handler = self

    def serve(self, url, body, status=200, ctype="text/html; charset=utf-8"):
        self.pages[url] = (body, status, ctype)

    def cloak(self, url, fn):
        self.pages[url] = fn

    def __call__(self, data):
        url = data.get("url", "")
        hdrs = data.get("headers") or {}
        self.requests.append({"url": url, "headers": hdrs})
        entry = self.pages.get(url)
        if entry is None:
            return {"ok": {"response": {"status": 404, "headers": {}, "body": b"not found"}}}
        if callable(entry):
            entry = entry(hdrs)
        body, status, ctype = entry
        if isinstance(body, str):
            body = body.encode("utf-8")
        h = {"content-type": ctype.encode()} if ctype is not None else {}
        return {"ok": {"response": {"status": status, "headers": h, "body": body}}}


def ua_of(headers) -> str:
    if isinstance(headers, dict):
        for k, v in headers.items():
            if str(k).lower() == "user-agent":
                return v.decode() if isinstance(v, (bytes, bytearray)) else str(v)
    if isinstance(headers, list):
        for k, v in headers:
            if str(k).lower() == "user-agent":
                return v.decode() if isinstance(v, (bytes, bytearray)) else str(v)
    return ""
