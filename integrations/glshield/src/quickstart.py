# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# The README quick start as a whole contract: glshield is pasted at the marker by build.py.
from genlayer import *

# @@GLSHIELD@@


class Quickstart(gl.Contract):
    answer: str

    def __init__(self):
        self.answer = ""

    @gl.public.write
    def check(self, url: str) -> None:
        r = gls_run("Does this page say the event is cancelled?", "", {"answer": ("YES", "NO")}, url=url)
        self.answer = r["answer"].get("answer", r["status"])

    @gl.public.view
    def get(self) -> str:
        return self.answer
