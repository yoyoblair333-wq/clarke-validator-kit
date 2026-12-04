# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ODProbe - two levers for replicating Optimistic Democracy's security arithmetic on studionet
===========================================================================================

    vote(agree_pct) -> str   Each seat that validates (the leader's own check included) agrees
                             with probability agree_pct/100, drawn from os.urandom inside the
                             validator function. Seats are independent by construction, so the
                             round, rotation and appeal outcomes have an exact binomial answer
                             that the live counts can be compared with.

    judge(question, text) -> "yes" | "no" | "invalid"
                             The leader's LLM answers a yes/no question about a text; validators
                             re-run the prompt with their own LLM and agree only on an identical
                             label (strict_eq). Same prompt as research/jury-vs-single, so seat
                             errors can be compared with that study's gold-labelled receipts.

Nothing of value is stored; a counter makes each call a state change. Caller errors start
with [EXPECTED].
"""

from genlayer import *

import re

LABELS = ("yes", "no")


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def need(s: str, lo: int, hi: int, what: str) -> str:
    t = " ".join(str(s or "").split())
    if not (lo <= len(t) <= hi):
        fail(f"{what} must be {lo}-{hi} characters")
    return t


def judge_prompt(question: str, text: str) -> str:
    return ("You are a careful legal analyst. Answer the yes/no question about the text below. "
            "Base the answer only on the text and on any rule stated in it; if the text does not "
            "establish that the answer is yes, answer no.\n"
            'Reply with JSON only: {"answer": "yes"} or {"answer": "no"}.\n\n'
            "Question: " + question + "\n\nText:\n" + text)


def answer_of(out) -> str:
    if isinstance(out, dict):
        v = out.get("answer")
        if not isinstance(v, str):
            return "invalid"
        out = v
    words = set(re.sub(r"[^a-z]", " ", str(out).lower()).split())
    hits = [w for w in LABELS if w in words]
    return hits[0] if len(hits) == 1 else "invalid"


class ODProbe(gl.Contract):
    calls: u256

    def __init__(self):
        self.calls = u256(0)

    @gl.public.write
    def vote(self, agree_pct: int) -> str:
        if agree_pct < 0 or agree_pct > 100:
            fail("agree_pct must be 0-100")
        self.calls = u256(int(self.calls) + 1)

        def leader() -> str:
            import os
            return os.urandom(4).hex()

        def validator(res) -> bool:
            import os
            if not isinstance(res, gl.vm.Return):
                return False
            return os.urandom(1)[0] % 100 < agree_pct

        return gl.vm.run_nondet_unsafe(leader, validator)

    @gl.public.write
    def judge(self, question: str, text: str) -> str:
        q = need(question, 10, 400, "question")
        t = need(text, 20, 4000, "text")
        self.calls = u256(int(self.calls) + 1)
        prompt = judge_prompt(q, t)

        def run() -> str:
            return answer_of(gl.nondet.exec_prompt(prompt, response_format="json"))
        return gl.eq_principle.strict_eq(run)

    @gl.public.view
    def call_count(self) -> int:
        return int(self.calls)
