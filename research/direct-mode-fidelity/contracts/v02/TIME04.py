# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case TIME04: datetime.utcnow() agrees with the message datetime"""
from genlayer import *
import datetime
import warnings
warnings.simplefilter('ignore')


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message_raw["datetime"]).replace("Z", "+00:00"))
        u = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc)
        return abs((u - md).total_seconds()) < 5.0

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
