# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Poll(gl.Contract):
    votes: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def vote(self, voter: str, choice: str) -> None:
        self.votes[voter] = choice

    @gl.public.view
    def voters(self) -> set[str]:
        return {name for name in self.votes}
