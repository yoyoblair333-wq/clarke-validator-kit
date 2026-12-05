# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case TIME04: datetime.utcnow() agrees with the message datetime"""
import genlayer as gl
from genlayer import *
import datetime
import warnings
warnings.simplefilter('ignore')


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message.raw["datetime"]).replace("Z", "+00:00"))
        u = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc)
        return abs((u - md).total_seconds()) < 5.0

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
