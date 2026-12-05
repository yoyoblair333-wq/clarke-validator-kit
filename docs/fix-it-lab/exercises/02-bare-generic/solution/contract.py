# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Scoreboard(gl.Contract):
    scores: TreeMap[str, u32]

    def __init__(self):
        pass

    @gl.public.write
    def add_points(self, player: str, points: u32) -> None:
        self.scores[player] = self.scores.get(player, u32(0)) + points

    @gl.public.view
    def score_of(self, player: str) -> int:
        return self.scores.get(player, u32(0))
