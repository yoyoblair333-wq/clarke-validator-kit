# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: WALL_CLOCK. GenVM answers every clock with the transaction's datetime.
import datetime

from genlayer import *


class Stamp(gl.Contract):
    at: str

    def __init__(self):
        self.at = ""

    @gl.public.write
    def stamp(self) -> str:
        self.at = datetime.datetime.now(datetime.timezone.utc).isoformat()   # = the tx datetime, not "now"
        return self.at
