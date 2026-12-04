# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *


class Caller(gl.Contract):
    last: str

    def __init__(self):
        self.last = ""

    @gl.public.view
    def get_last(self) -> str:
        return self.last

    # emits one internal message: Storage(target).update_storage(value)
    @gl.public.write
    def poke(self, target: str, value: str) -> None:
        self.last = value
        gl.get_contract_at(Address(target)).emit().update_storage(value)
