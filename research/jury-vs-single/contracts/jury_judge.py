# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
JuryJudge - one yes/no judgement per transaction, decided by GenLayer consensus
===============================================================================

    judge(question, text) -> "yes" | "no" | "invalid"

The leader's LLM answers the question about the text and the answer is reduced to a canonical
label in code. Validators re-run the same prompt with their own LLM and vote agree only if their
label is exactly the leader's (gl.eq_principle.strict_eq). This is the "compare a small canonical
value strictly" pattern that research/equivalence-benchmark found fastest and most stable.

Because the label is binary, every validator's vote reveals its own label: agree = the leader's
label, disagree = a different label (the other answer, or "invalid"). That is what lets the
benchmark score each model separately from the jury.

Nothing but a decision counter is stored, so the receipt's leader result is the measured output.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re

MAX_QUESTION = 400
MAX_TEXT = 4000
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
    """Canonical label from the model's reply: 'yes', 'no', or 'invalid'. Accepts the JSON object
    the prompt asks for, or a bare word; anything else (both words, neither, other keys) is
    'invalid' rather than a guess."""
    if isinstance(out, dict):
        v = out.get("answer")
        if not isinstance(v, str):
            return "invalid"
        out = v
    words = set(re.sub(r"[^a-z]", " ", str(out).lower()).split())
    hits = [w for w in LABELS if w in words]
    return hits[0] if len(hits) == 1 else "invalid"


class JuryJudge(gl.Contract):
    decisions: u256

    def __init__(self):
        self.decisions = u256(0)

    @gl.public.write
    def judge(self, question: str, text: str) -> str:
        q = need(question, 10, MAX_QUESTION, "question")
        t = need(text, 20, MAX_TEXT, "text")
        self.decisions = u256(int(self.decisions) + 1)
        prompt = judge_prompt(q, t)

        def run() -> str:
            return answer_of(gl.nondet.exec_prompt(prompt, response_format="json"))
        return gl.eq_principle.strict_eq(run)

    @gl.public.view
    def decision_count(self) -> int:
        return int(self.decisions)
