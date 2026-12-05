# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case SBX03: start a thread"""
from genlayer import *
import threading


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> int:
        out = []
        t = threading.Thread(target=lambda: out.append(1))
        t.start()
        t.join()
        return len(out)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
