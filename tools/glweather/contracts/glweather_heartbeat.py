# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
GLWeatherHeartbeat - a fixed-workload probe for LLM provider weather on GenLayer.

Every `beat(tag)` asks each seated validator's model the same trivial question and requires strict equality on
a one-word answer. Because the prompt never changes, the receipt of each beat (which seats agreed, disagreed,
timed out or were cancelled at early quorum, and through which gateway) measures the providers and gateways,
not the contract mix. `glweather heartbeat` sends one beat per interval and appends the receipt to the
dashboard's data.

    beat(tag)   one LLM call per seat; returns and stores {"n", "tag", "word"}
    get()       the last record
    count()     number of beats so far
"""

from genlayer import *
import json

PROMPT = "Is the number 7 a prime number? Answer with one word: YES or NO."


def _word(s: str) -> str:
    s = (s or "").strip().upper()
    for w in ("YES", "NO"):
        if w in s:
            return w
    return "OTHER"


class GLWeatherHeartbeat(gl.Contract):
    beats: u256
    last: str

    def __init__(self):
        self.beats = u256(0)
        self.last = ""

    @gl.public.write
    def beat(self, tag: str) -> str:
        def run() -> str:
            return _word(gl.nondet.exec_prompt(PROMPT))

        word = gl.eq_principle.strict_eq(run)
        self.beats = u256(int(self.beats) + 1)
        self.last = json.dumps({"n": int(self.beats), "tag": tag[:64], "word": word}, sort_keys=True)
        return self.last

    @gl.public.view
    def get(self) -> str:
        return self.last

    @gl.public.view
    def count(self) -> int:
        return int(self.beats)
