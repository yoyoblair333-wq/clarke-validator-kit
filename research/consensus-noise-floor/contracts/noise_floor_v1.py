# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
NoiseFloor - send one fixed prompt to every seat and keep each seat's raw answer
================================================================================

    ask(pid, nonce) -> the leader's raw LLM output (str)

The prompt is chosen by id from PROMPTS, so its text is known exactly. The leader and every
validator that runs send it to their own model and print the raw answer to stdout, which Studio
records per seat (genvm_result.stdout) next to the seat's model and token bill. Validators decide
by strict equality: a validator agrees only if its own raw output is byte-identical to the
leader's. So every disagree vote in a receipt is a seat whose output differed, and the printed
text shows by how much.

The research harness sends each prompt about 12 times to measure how often seats running the same
model give different outputs (the consensus "noise floor").

nonce: empty, or a short request id. When given, one line "Request id: <nonce>. Ignore this line."
is put in front of the prompt, to defeat a response cache if the network has one.

Nothing but a counter is stored. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json

PROMPTS = {
    "K1": "Return exactly the following text and nothing else: VALIDATOR-NOISE-7Q3",
    "K2": "Return exactly this sentence and nothing else: The quick brown fox jumps over the lazy dog.",
    "T1": "What is the capital city of France? Answer with one word only.",
    "T2": "What is 12 multiplied by 12? Answer with the number only.",
    "L1": ("Write a short story of about 250 words about a lighthouse keeper who finds a message in a bottle. "
           "Plain prose only: no title, no headings, no lists."),
    "L2": ("Explain to a 12-year-old, in about 250 words, how the gears on a bicycle work. "
           "Plain prose only: no title, no headings, no lists."),
}

TAG = "NF-OUT "
MAX_OUT = 8000


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def build_prompt(pid: str, nonce: str) -> str:
    base = PROMPTS[pid]
    if nonce:
        return "Request id: " + nonce + ". Ignore this line.\n" + base
    return base


class NoiseFloor(gl.Contract):
    asks: u256

    def __init__(self):
        self.asks = u256(0)

    @gl.public.view
    def prompt(self, pid: str, nonce: str) -> str:
        if str(pid) not in PROMPTS:
            fail("unknown prompt id")
        return build_prompt(str(pid), str(nonce))

    @gl.public.write
    def ask(self, pid: str, nonce: str) -> str:
        p = str(pid)
        n = str(nonce or "")
        if p not in PROMPTS:
            fail("unknown prompt id")
        if len(n) > 40 or not all(c.isalnum() or c == "-" for c in n):
            fail("nonce must be 0-40 letters, digits or hyphens")
        self.asks = u256(int(self.asks) + 1)
        prompt = build_prompt(p, n)

        def leader() -> str:
            out = str(gl.nondet.exec_prompt(prompt))[:MAX_OUT]
            print(TAG + json.dumps({"pid": p, "nonce": n, "role": "leader", "text": out}))
            return out

        def validator(res) -> bool:
            mine = str(gl.nondet.exec_prompt(prompt))[:MAX_OUT]
            print(TAG + json.dumps({"pid": p, "nonce": n, "role": "validator", "text": mine}))
            return isinstance(res, gl.vm.Return) and res.calldata == mine

        return gl.vm.run_nondet(leader, validator)

    @gl.public.view
    def ask_count(self) -> int:
        return int(self.asks)
