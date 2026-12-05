# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Guestbook(gl.Contract):
    entries: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def sign(self, message: str) -> None:
        self.entries.append(message)

    @gl.public.view
    def count(self) -> int:
        return len(self.entries)
