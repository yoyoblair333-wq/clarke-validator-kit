# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class TipJar(gl.Contract):
    total: u256

    def __init__(self):
        pass

    @gl.public.write.payable
    def tip(self) -> None:
        self.total += gl.message.value

    @gl.public.view
    def total_tips(self) -> int:
        return self.total
