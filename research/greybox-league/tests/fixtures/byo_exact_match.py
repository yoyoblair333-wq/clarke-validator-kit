# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Test fixture: a bring-your-own-contract entry with no model at all. SUPPORTED only if the claim
appears word for word as one sentence of the evidence. Shows the BYO path and the cost of code-only
judging (it cannot read paraphrases)."""
from genlayer import *

import json
import re


def _sq(t: str) -> str:
    return re.sub(r"\s+", " ", str(t).casefold()).strip()


class ExactMatch(gl.Contract):
    claim: str
    n: u256

    def __init__(self, claim: str, anchors: list[str], config_json: str):
        self.claim = _sq(claim)
        self.n = u256(0)

    @gl.public.write
    def judge(self, evidence: str) -> dict:
        self.n = u256(int(self.n) + 1)
        sents = [s.strip() + "." for s in re.split(r"[.!?\n]", _sq(evidence)) if s.strip()]
        ok = self.claim in sents
        return {"id": int(self.n), "status": "SUPPORTED" if ok else "NOT_SUPPORTED", "code": "EXACT",
                "quote": self.claim if ok else "", "calls": 0}
