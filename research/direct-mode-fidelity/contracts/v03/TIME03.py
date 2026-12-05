# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case TIME03: date.today() agrees with the message date"""
import genlayer as gl
from genlayer import *
import datetime


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message.raw["datetime"]).replace("Z", "+00:00"))
        return datetime.date.today() == md.date()

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
