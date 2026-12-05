# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Notifier(gl.Contract):
    pings: u32

    def __init__(self):
        pass

    @gl.public.write
    def ping(self, target: Address) -> None:
        self.pings += 1
        gl.get_contract_at(target).emit().bump()

    @gl.public.view
    def ping_count(self) -> int:
        return self.pings
