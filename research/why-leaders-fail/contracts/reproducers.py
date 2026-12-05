# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Minimal reproducers for the leader-error classes found on Studionet, each with a fixed twin.

Each pair is one method that fails and one that does the same job correctly. scripts/repro.py calls them and
data/repro_run.json records both transactions; verify.py re-classifies both receipts.
"""
import json

from genlayer import *


class Reproducers(gl.Contract):
    balances: TreeMap[str, u256]
    note: str

    def __init__(self):
        self.balances["alice"] = u256(10)
        self.note = ""

    # DELIBERATE_REVERT: the contract refuses bad input with a UserError. The "fix" is on the caller's side:
    # check the input (or the contract's view) before sending. Same method, valid argument.
    @gl.public.write
    def deposit(self, amount: int) -> int:
        if amount <= 0:
            raise gl.vm.UserError("[EXPECTED] amount must be positive")
        self.balances["alice"] = u256(int(self.balances["alice"]) + amount)
        return int(self.balances["alice"])

    # UNCAUGHT_EXCEPTION (KeyError): reading a missing TreeMap key raises; the fix reads with a default.
    @gl.public.write
    def balance_of_bad(self, who: str) -> int:
        self.note = "read " + who
        return int(self.balances[who])

    @gl.public.write
    def balance_of_fixed(self, who: str) -> int:
        self.note = "read " + who
        return int(self.balances.get(who, u256(0)))

    # NONDET_RULE: a model call outside a non-deterministic block is refused by GenVM ("6: forbidden").
    @gl.public.write
    def ask_bad(self) -> str:
        self.note = gl.nondet.exec_prompt("Reply with exactly the word ok and nothing else.")
        return self.note

    @gl.public.write
    def ask_fixed(self) -> str:
        def leader() -> str:
            answer = gl.nondet.exec_prompt("Reply with exactly the word ok and nothing else.")
            return "ok" if "ok" in answer.lower() else "other"
        self.note = gl.eq_principle.strict_eq(leader)
        return self.note

    # MODEL_OUTPUT_PARSE: json.loads on a free-text model answer fails inside the leader's block; the fix asks for
    # JSON with response_format="json" and reads the field defensively.
    @gl.public.write
    def parse_bad(self) -> str:
        def leader() -> str:
            answer = gl.nondet.exec_prompt("Reply with exactly the word ok and nothing else.")
            return str(json.loads(answer)["status"])
        self.note = gl.eq_principle.strict_eq(leader)
        return self.note

    @gl.public.write
    def parse_fixed(self) -> str:
        def leader() -> str:
            answer = gl.nondet.exec_prompt('Return the JSON object {"status": "ok"} and nothing else.',
                                           response_format="json")
            status = answer.get("status") if isinstance(answer, dict) else None
            return "ok" if status == "ok" else "other"
        self.note = gl.eq_principle.strict_eq(leader)
        return self.note

    # RETURN_NOT_ENCODABLE: a float cannot be encoded as a return value; the fix returns a string.
    @gl.public.write
    def ratio_bad(self) -> float:
        self.note = "ratio"
        return 1 / 4

    @gl.public.write
    def ratio_fixed(self) -> str:
        self.note = "ratio"
        return str(1 / 4)

    # CALL_ARGS_MISMATCH is reproduced by calling `deposit` with two arguments (fixed twin: one argument).
