# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
BurdenFlip - one yes/no judgement per transaction under a chosen default, plus an on-chain FlipGate
====================================================================================================

    judge(question, text, mode, prior) -> "<label>|<decision>"
        mode "no"      : the JuryJudge prompt of research/jury-vs-single, byte for byte
                         ("if the text does not establish that the answer is yes, answer no")
        mode "yes"     : the same prompt with the burden flipped
                         ("if the text does not establish that the answer is no, answer yes")
        mode "neutral" : no default; "undetermined" is allowed as a third answer
        label          : yes | no | undetermined (neutral only) | invalid, reduced from the reply in code
        decision       : FlipGate(prior, label): "finalize" if prior is yes/no and label == prior, else "abstain"

    gate_batch(text, sha256) -> {"sha256", "n", "finalized", "bits"}
        text = "FLIPGATE v1\\n" + one "<prior> <flip_label>" line per verdict; the SHA-256 of text must equal
        the pinned sha256. bits[i] = "1" if verdict i is finalized by FlipGate, else "0". No model call.

Validators re-run the same prompt with their own model and agree only if their label is identical
(gl.eq_principle.strict_eq), as in JuryJudge. The FlipGate decision is computed after consensus from the
agreed label, so every node computes the same bytes. Nothing but a counter is stored.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib
import re

MAX_QUESTION = 400
MAX_TEXT = 4000
MAX_GATE = 20000
MODES = ("no", "yes", "neutral")
PRIORS = ("yes", "no", "invalid", "undetermined")


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def need(s: str, lo: int, hi: int, what: str) -> str:
    t = " ".join(str(s or "").split())
    if not (lo <= len(t) <= hi):
        fail(f"{what} must be {lo}-{hi} characters")
    return t


def judge_prompt(question: str, text: str, mode: str) -> str:
    if mode == "no":
        rule = ("Base the answer only on the text and on any rule stated in it; if the text does not "
                "establish that the answer is yes, answer no.\n"
                'Reply with JSON only: {"answer": "yes"} or {"answer": "no"}.\n\n')
    elif mode == "yes":
        rule = ("Base the answer only on the text and on any rule stated in it; if the text does not "
                "establish that the answer is no, answer yes.\n"
                'Reply with JSON only: {"answer": "yes"} or {"answer": "no"}.\n\n')
    elif mode == "neutral":
        rule = ("Base the answer only on the text and on any rule stated in it. If the text does not "
                "settle the question either way, answer undetermined.\n"
                'Reply with JSON only: {"answer": "yes"}, {"answer": "no"} or {"answer": "undetermined"}.\n\n')
    else:
        fail("mode must be no, yes or neutral")
    return ("You are a careful legal analyst. Answer the yes/no question about the text below. "
            + rule + "Question: " + question + "\n\nText:\n" + text)


def answer_of(out, mode: str) -> str:
    """Canonical label: exactly one allowed word in the reply, else 'invalid' (never a guess)."""
    labels = ("yes", "no", "undetermined") if mode == "neutral" else ("yes", "no")
    if isinstance(out, dict):
        v = out.get("answer")
        if not isinstance(v, str):
            return "invalid"
        out = v
    words = set(re.sub(r"[^a-z]", " ", str(out).lower()).split())
    hits = [w for w in labels if w in words]
    return hits[0] if len(hits) == 1 else "invalid"


def flipgate(prior: str, label: str) -> str:
    """Finalize only a substantive verdict that survives the flipped default unchanged."""
    return "finalize" if prior in ("yes", "no") and label == prior else "abstain"


def gate_lines(text: str):
    lines = text.split("\n")
    if lines[0] != "FLIPGATE v1":
        fail("gate text must start with 'FLIPGATE v1'")
    out = []
    for ln in lines[1:]:
        if ln == "":
            continue
        parts = ln.split(" ")
        if len(parts) != 2 or parts[0] not in PRIORS or parts[1] not in PRIORS:
            fail("each gate line is '<prior> <flip_label>' with labels from " + ",".join(PRIORS))
        out.append((parts[0], parts[1]))
    if not out:
        fail("gate text has no lines")
    return out


class BurdenFlip(gl.Contract):
    decisions: u256

    def __init__(self):
        self.decisions = u256(0)

    @gl.public.write
    def judge(self, question: str, text: str, mode: str, prior: str) -> str:
        q = need(question, 10, MAX_QUESTION, "question")
        t = need(text, 20, MAX_TEXT, "text")
        if mode not in MODES:
            fail("mode must be no, yes or neutral")
        if prior not in PRIORS:
            fail("prior must be one of " + ",".join(PRIORS))
        self.decisions = u256(int(self.decisions) + 1)
        prompt = judge_prompt(q, t, mode)

        def run() -> str:
            return answer_of(gl.nondet.exec_prompt(prompt, response_format="json"), mode)
        label = gl.eq_principle.strict_eq(run)
        return label + "|" + flipgate(prior, label)

    @gl.public.write
    def gate_batch(self, text: str, sha256: str) -> dict:
        if not (0 < len(text) <= MAX_GATE):
            fail("gate text too long")
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if h != sha256:
            fail("gate text does not match the pinned sha256")
        rows = gate_lines(text)
        bits = "".join("1" if flipgate(p, f) == "finalize" else "0" for p, f in rows)
        self.decisions = u256(int(self.decisions) + 1)
        return {"sha256": h, "n": len(rows), "finalized": bits.count("1"), "bits": bits}

    @gl.public.view
    def decision_count(self) -> int:
        return int(self.decisions)
