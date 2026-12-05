# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class TicketMachine(gl.Contract):
    issued: u32

    def __init__(self):
        pass

    @gl.public.write
    def next_ticket(self) -> int:
        self.issued += 1
        return self.issued
