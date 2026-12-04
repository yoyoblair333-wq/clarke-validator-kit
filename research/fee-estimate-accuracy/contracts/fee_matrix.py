# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FeeMatrix - one method per transaction type, so the SDK's fee estimate can be compared with
what the same call actually costs on studionet.

    simple()            deterministic write: one counter increment
    fetch(url)          one web request in a strict-equality non-deterministic block
                        (validators must see the same status code and first 64 bytes)
    llm_one()           one LLM call, answer normalised to a single word, strict equality
    llm_multi(k)        k LLM calls inside one non-deterministic block, strict equality
    store_big(n)        writes an n-character string to storage
    disagree()          a non-deterministic block that every validator rejects, used to
                        produce leader rotations (and an Undetermined round)

Nothing here is useful as an application; it exists only to price transaction types.
"""

from genlayer import *


def _word(s: str) -> str:
    s = (s or "").strip().upper()
    for w in ("YES", "NO"):
        if w in s:
            return w
    return "OTHER"


class FeeMatrix(gl.Contract):
    counter: u256
    last: str
    blob: str

    def __init__(self):
        self.counter = u256(0)
        self.last = ""
        self.blob = ""

    @gl.public.write
    def simple(self) -> int:
        self.counter = u256(int(self.counter) + 1)
        return int(self.counter)

    @gl.public.write
    def fetch(self, url: str) -> str:
        def run() -> str:
            r = gl.nondet.web.get(url)
            body = (r.body or b"")[:64].decode("utf-8", "replace")
            return str(r.status) + ":" + body

        v = gl.eq_principle.strict_eq(run)
        self.last = v[:80]
        return v[:80]

    @gl.public.write
    def llm_one(self) -> str:
        def run() -> str:
            return _word(gl.nondet.exec_prompt("Is the number 7 a prime number? Answer with one word: YES or NO."))

        v = gl.eq_principle.strict_eq(run)
        self.last = v
        return v

    @gl.public.write
    def llm_multi(self, k: int) -> str:
        qs = [
            "Is the number 7 a prime number? Answer with one word: YES or NO.",
            "Is water wet? Answer with one word: YES or NO.",
            "Is the sky green on a clear day? Answer with one word: YES or NO.",
            "Is Paris the capital of France? Answer with one word: YES or NO.",
            "Is 10 smaller than 3? Answer with one word: YES or NO.",
        ]

        def run() -> str:
            out = []
            for i in range(k):
                out.append(_word(gl.nondet.exec_prompt(qs[i % len(qs)])))
            return ",".join(out)

        v = gl.eq_principle.strict_eq(run)
        self.last = v[:80]
        return v[:80]

    @gl.public.write
    def store_big(self, n: int) -> int:
        self.blob = "x" * n
        return len(self.blob)

    @gl.public.write
    def disagree(self) -> str:
        def leader() -> str:
            return "proposal"

        def validator(res) -> bool:
            return False

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "disagree:" + v
        return v

    @gl.public.view
    def state(self) -> dict:
        return {"counter": int(self.counter), "last": self.last, "blob_len": len(self.blob)}
