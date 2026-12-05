# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        leader = lambda: "apple" in gl.nondet.exec_prompt("Reply with the single word: apple").lower()
        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and isinstance(res.calldata, bool)
        self.state = str(gl.vm.run_nondet(leader, validator))

    @gl.public.view
    def get(self) -> str:
        return self.state
