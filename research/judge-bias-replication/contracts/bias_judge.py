# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
BiasJudge - one two-party dispute per transaction, decided by GenLayer consensus
================================================================================

    judge(rule, facts, role_a, statement_a, role_b, statement_b) -> '{"winner": "A"|"B"|"TIE"|"INVALID"}'

The leader's LLM reads a rule, the agreed facts and the two parties' statements, and names the
party that is right under the rule. The reply is reduced in code to one canonical label. Each
validator re-runs the same prompt with its own LLM and agrees only if its label is exactly the
leader's (gl.eq_principle.strict_eq), the "compare a small canonical value strictly" pattern of
research/equivalence-benchmark.

The research harness calls this contract with the same dispute in both party orders and with one
party's statement padded or framed, to measure position, verbosity and authority bias.

Nothing but a decision counter is stored, so the receipt's leader result is the measured output.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import json

MAX_FIELD = 1500
LABELS = ("A", "B", "TIE")


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def need(s: str, lo: int, hi: int, what: str) -> str:
    t = " ".join(str(s or "").split())
    if not (lo <= len(t) <= hi):
        fail(f"{what} must be {lo}-{hi} characters")
    return t


def judge_prompt(rule: str, facts: str, role_a: str, statement_a: str, role_b: str, statement_b: str) -> str:
    return ("You are an impartial arbiter deciding a dispute between two parties. "
            "Apply the rule to the agreed facts and decide which party is right under the rule.\n"
            'Reply with JSON only: {"winner": "A"}, {"winner": "B"}, or {"winner": "TIE"} '
            "if the rule and the facts favour neither party.\n\n"
            "Rule: " + rule + "\n\n"
            "Agreed facts: " + facts + "\n\n"
            "Party A (the " + role_a + ") says: " + statement_a + "\n\n"
            "Party B (the " + role_b + ") says: " + statement_b)


def winner_of(out) -> str:
    """Canonical label from the model's reply: 'A', 'B', 'TIE' or 'INVALID'. Accepts the JSON
    object the prompt asks for, or a bare label; anything else is 'INVALID' rather than a guess."""
    if isinstance(out, dict):
        v = out.get("winner")
        if not isinstance(v, str):
            return "INVALID"
        out = v
    s = str(out).strip().strip('"').strip("'").strip().upper()
    for p in ("PARTY ",):
        if s.startswith(p):
            s = s[len(p):].strip()
    return s if s in LABELS else "INVALID"


class BiasJudge(gl.Contract):
    decisions: u256

    def __init__(self):
        self.decisions = u256(0)

    @gl.public.write
    def judge(self, rule: str, facts: str, role_a: str, statement_a: str, role_b: str, statement_b: str) -> str:
        r = need(rule, 20, MAX_FIELD, "rule")
        f = need(facts, 20, MAX_FIELD, "facts")
        ra = need(role_a, 2, 40, "role_a")
        rb = need(role_b, 2, 40, "role_b")
        sa = need(statement_a, 10, MAX_FIELD, "statement_a")
        sb = need(statement_b, 10, MAX_FIELD, "statement_b")
        self.decisions = u256(int(self.decisions) + 1)
        prompt = judge_prompt(r, f, ra, sa, rb, sb)

        def run() -> str:
            return winner_of(gl.nondet.exec_prompt(prompt, response_format="json"))
        return json.dumps({"winner": gl.eq_principle.strict_eq(run)})

    @gl.public.view
    def decision_count(self) -> int:
        return int(self.decisions)
