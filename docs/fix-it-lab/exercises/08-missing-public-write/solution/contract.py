# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Shop(gl.Contract):
    paused: bool
    owner: Address

    def __init__(self):
        self.owner = gl.message.sender_address

    @gl.public.write
    def pause(self) -> None:
        if gl.message.sender_address != self.owner:
            raise gl.vm.UserError("only the owner can pause")
        self.paused = True

    @gl.public.view
    def is_paused(self) -> bool:
        return self.paused
