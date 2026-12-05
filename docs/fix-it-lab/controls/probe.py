# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Probe(gl.Contract):
    n: u32
    seen: str

    def __init__(self):
        pass

    # R1 public
    def hidden(self) -> int:
        return 1

    @gl.public.view
    def shown(self) -> int:
        return 1

    # R2 payable
    @gl.public.write
    def take_np(self) -> None:
        pass

    @gl.public.write.payable
    def take_p(self) -> None:
        pass

    # R3 view
    @gl.public.view
    def bump_in_view(self) -> int:
        self.n += 1
        return self.n

    @gl.public.write
    def bump_in_write(self) -> int:
        self.n += 1
        return self.n

    @gl.public.view
    def get_n(self) -> int:
        return self.n

    # R4 return
    @gl.public.view
    def ret_float(self) -> float:
        return 0.5

    @gl.public.view
    def ret_str(self) -> str:
        return "0.5"

    # R5 nondet
    @gl.public.write
    def web_outside(self) -> None:
        self.seen = gl.nondet.web.get("https://probe.example.test/").body.decode()

    @gl.public.write
    def web_inside(self) -> None:
        self.seen = gl.eq_principle.strict_eq(
            lambda: gl.nondet.web.get("https://probe.example.test/").body.decode()
        )

    # R6 json
    @gl.public.write
    def prompt_text(self) -> None:
        self.seen = type(gl.eq_principle.strict_eq(lambda: gl.nondet.exec_prompt("probe"))).__name__

    @gl.public.write
    def prompt_json(self) -> None:
        self.seen = type(
            gl.eq_principle.strict_eq(lambda: gl.nondet.exec_prompt("probe", response_format="json"))
        ).__name__

    @gl.public.view
    def get_seen(self) -> str:
        return self.seen
