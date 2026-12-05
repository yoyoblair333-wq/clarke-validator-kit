# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case TIME03: date.today() agrees with the message date"""
from genlayer import *
import datetime


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message_raw["datetime"]).replace("Z", "+00:00"))
        return datetime.date.today() == md.date()

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
