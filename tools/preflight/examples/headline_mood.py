# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""A nondeterministic function that is not in a contract yet, for `preflight run` with
"function": "headline_mood.py:mood". preflight wraps it in a throw-away harness contract.

mood() asks for a one-word answer and compares the raw reply with strict_eq. It does not
lowercase or strip punctuation, so "Positive" and "positive." count as different answers.
mood_canonical() is the same question with the reply mapped onto a fixed list first.
"""

from genlayer import *

import re

MOODS = ("positive", "negative", "neutral")


def ask(headline: str) -> str:
    return str(gl.nondet.exec_prompt(
        "What is the mood of this news headline? Reply with one word: positive, negative or "
        "neutral.\n\nHeadline: " + headline)).strip()


def mood(headline: str) -> str:
    def run() -> str:
        return ask(headline)
    return gl.eq_principle.strict_eq(run)


def mood_canonical(headline: str) -> str:
    def run() -> str:
        words = re.sub(r"[^a-z]", " ", ask(headline).lower()).split()
        hits = [w for w in words if w in MOODS]
        return hits[0] if hits else "unknown"
    return gl.eq_principle.strict_eq(run)
