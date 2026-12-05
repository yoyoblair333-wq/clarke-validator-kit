# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Bank(gl.Contract):
    count: u32
    deposits: u256

    def __init__(self):
        pass

    @gl.public.write
    def bump(self) -> int:
        self.count += 1
        return self.count

    @gl.public.write.payable
    def deposit(self) -> None:
        self.deposits += gl.message.value

    @gl.public.view
    def state(self) -> list[int]:
        return [self.count, self.deposits]
