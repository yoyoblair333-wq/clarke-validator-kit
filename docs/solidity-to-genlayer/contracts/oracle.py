# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 29-30: web data and LLM calls."""
import re

from genlayer import *


class Oracle(gl.Contract):
    url: str
    first_line: str
    answer: i64

    def __init__(self, url: str):
        self.url = url

    # --8<-- [start:p29-web]
    @gl.public.write
    def refresh(self) -> None:
        url = self.url  # read storage before the non-deterministic block

        def fetch() -> str:
            body = gl.nondet.web.get(url).body.decode("utf-8")
            return body.splitlines()[0].strip()

        self.first_line = gl.eq_principle.strict_eq(fetch)  # every validator fetches and must match
    # --8<-- [end:p29-web]

    # --8<-- [start:p30-llm]
    @gl.public.write
    def ask(self) -> None:
        def answer() -> int:
            reply = gl.nondet.exec_prompt("What is 17 + 25? Reply with the number only.")
            return int(re.findall(r"-?\d+", reply)[0])

        self.answer = gl.eq_principle.strict_eq(answer)  # validators ask their own model and compare
    # --8<-- [end:p30-llm]

    @gl.public.view
    def get_state(self) -> dict:
        return {"first_line": self.first_line, "answer": self.answer}
