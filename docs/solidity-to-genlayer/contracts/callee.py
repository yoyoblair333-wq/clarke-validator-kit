# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 12, 26, 27: the contract that is called."""
from genlayer import *


class Callee(gl.Contract):
    hits: u256
    last_sender: str
    last_origin: str

    def __init__(self):
        pass

    # --8<-- [start:p27-callee]
    @gl.public.write
    def hit(self) -> None:
        self.hits += 1
        self.last_sender = gl.message.sender_address.as_hex  # the calling contract
        self.last_origin = gl.message.origin_address.as_hex  # the account that signed

    @gl.public.write
    def fail(self) -> None:
        self.hits += 100
        raise gl.vm.UserError("callee refused")
    # --8<-- [end:p27-callee]

    # --8<-- [start:p26-callee]
    @gl.public.view
    def get_hits(self) -> int:
        return self.hits
    # --8<-- [end:p26-callee]

    @gl.public.view
    def who_called_view(self) -> dict:
        return {"sender": gl.message.sender_address.as_hex, "origin": gl.message.origin_address.as_hex,
                "stack": [a.as_hex for a in gl.message_raw["stack"]]}

    @gl.public.view
    def last_caller(self) -> dict:
        return {"hits": self.hits, "sender": self.last_sender, "origin": self.last_origin}
