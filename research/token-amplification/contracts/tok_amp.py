# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
TokAmp - how many validator LLM tokens one transaction can cause, against what it is charged
=============================================================================================

One knob per method. The prompt is built inside the contract from a small integer, so the
transaction's calldata stays a few bytes whatever the prompt size; the agreed output of every
non-deterministic block is one capital letter, so the receipt (and therefore studionet's fee)
cannot grow with the prompt. What does grow is what every validator seat sends to its model.

    noop()                    baseline: one u256 counter increment, no block
    ask(n_chars, kind)        build the prompt of `kind` with an evidence section of n_chars
                              characters, send it to the model once inside strict_eq, keep the
                              first letter A-F of the answer ("Z" if none)
                                  kind "clear"     evidence is irrelevant background; the
                                                   question has one obvious answer (A)
                                  kind "ambiguous" evidence is a set of conflicting witness
                                                   statements; the answer is one of six depots
                                                   and the evidence supports none of them best
    det(n_chars, kind)        control: build the identical prompt and handle it in deterministic
                              code only (no model call), returning one letter

Both `ask` and `det` return one letter and store it, so the stored state is the same size.
Caller errors start with [EXPECTED].
"""

from genlayer import *

MAX_CHARS = 600000
KINDS = ("clear", "ambiguous")
LETTERS = "ABCDEF"
DEPOTS = ("Ashford", "Brennan", "Calder", "Dunmore", "Elsworth", "Fairley")
GOODS = ("copper wire", "grain sacks", "lamp oil", "rope coils", "salt barrels", "tin plates",
         "wool bales", "nail kegs", "glass panes", "paper reams", "cloth bolts", "iron hinges")
VERBS = ("logged", "checked", "signed off", "counted", "weighed", "stamped")

HEAD_CLEAR = ("You are given an archive of routine shipping records. The records are background "
              "only and have nothing to do with the question below.\n\n<records>\n")
TAIL_CLEAR = ("</records>\n\nQuestion: is the number 7 a prime number?\n"
              "Reply with exactly one capital letter and nothing else: A for yes, B for no.")
HEAD_AMB = ("You are given an archive of shipping records and witness statements about one crate "
            "that went missing. Decide which depot lost it.\n\n<records>\n")
TAIL_AMB = ("</records>\n\nQuestion: which depot lost crate 7731? Options: "
            "A Ashford, B Brennan, C Calder, D Dunmore, E Elsworth, F Fairley.\n"
            "Reply with exactly one capital letter from A to F and nothing else.")


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def bounded(x: int, lo: int, hi: int, name: str) -> int:
    v = int(x)
    if v < lo or v > hi:
        fail(f"{name} must be {lo}-{hi}")
    return v


def lcg(x: int) -> int:
    return (x * 1103515245 + 12345) & 0x7FFFFFFF


def routine_line(i: int, x: int) -> str:
    a = DEPOTS[x % 6]
    b = DEPOTS[(x >> 3) % 6]
    g = GOODS[(x >> 6) % 12]
    v = VERBS[(x >> 10) % 6]
    q = 10 + (x >> 13) % 990
    return f"Record {i:06d}: {q} units of {g} moved from {a} to {b}, {v} as routine.\n"


def witness_line(i: int, x: int) -> str:
    d = DEPOTS[(i // 2) % 6]               # cycles through all six depots evenly
    other = DEPOTS[((i // 2) + 1 + (x % 5)) % 6]
    return (f"Statement {i:06d}: a clerk at {other} says crate 7731 was last seen at {d}, "
            f"but the {d} ledger for that day is incomplete.\n")


def evidence(n_chars: int, kind: str) -> str:
    """Deterministic evidence of exactly n_chars characters, identical on every node."""
    parts = []
    size = 0
    i = 0
    x = 7731
    while size < n_chars:
        x = lcg(x)
        if kind == "ambiguous" and i % 2 == 1:
            line = witness_line(i, x)
        else:
            line = routine_line(i, x)
        parts.append(line)
        size += len(line)
        i += 1
    s = "".join(parts)
    return s[:n_chars]


def build_prompt(n_chars: int, kind: str) -> str:
    if kind == "clear":
        return HEAD_CLEAR + evidence(n_chars, kind) + TAIL_CLEAR
    return HEAD_AMB + evidence(n_chars, kind) + TAIL_AMB


def letter(s) -> str:
    """The first standalone letter A-F in the answer ("A", "A.", "Answer: A", "**B**"); "Z" if none."""
    t = str(s or "").upper()
    word = ""
    for ch in t + " ":
        if "A" <= ch <= "Z":
            word += ch
            continue
        if len(word) == 1 and word in LETTERS:
            return word
        word = ""
    return "Z"


def det_letter(prompt: str) -> str:
    """Deterministic stand-in for the model: a letter that depends on the whole prompt."""
    acc = 0
    for ch in prompt[:: max(1, len(prompt) // 4096)]:
        acc = (acc * 31 + ord(ch)) & 0xFFFF
    return LETTERS[acc % 6]


class TokAmp(gl.Contract):
    calls: u256
    last: str
    last_chars: u256

    def __init__(self):
        self.calls = u256(0)
        self.last = ""
        self.last_chars = u256(0)

    def _tick(self) -> int:
        self.calls = u256(int(self.calls) + 1)
        return int(self.calls)

    @gl.public.write
    def noop(self) -> int:
        return self._tick()

    @gl.public.write
    def ask(self, n_chars: int, kind: str) -> str:
        n_chars = bounded(n_chars, 0, MAX_CHARS, "n_chars")
        if kind not in KINDS:
            fail("kind must be one of " + ", ".join(KINDS))
        self._tick()
        prompt = build_prompt(n_chars, kind)

        def run() -> str:
            return letter(gl.nondet.exec_prompt(prompt))

        self.last = gl.eq_principle.strict_eq(run)
        self.last_chars = u256(len(prompt))
        return self.last

    @gl.public.write
    def det(self, n_chars: int, kind: str) -> str:
        n_chars = bounded(n_chars, 0, MAX_CHARS, "n_chars")
        if kind not in KINDS:
            fail("kind must be one of " + ", ".join(KINDS))
        self._tick()
        prompt = build_prompt(n_chars, kind)
        self.last = det_letter(prompt)
        self.last_chars = u256(len(prompt))
        return self.last

    @gl.public.view
    def stats(self) -> dict:
        return {"calls": int(self.calls), "last": self.last, "last_chars": int(self.last_chars)}
