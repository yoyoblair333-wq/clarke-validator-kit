# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: RANDOM. Inside GenVM random_get is MT19937 seeded with sha3(message), so every
# validator draws the same number for the same transaction -- but no replay outside GenVM can.
import random

from genlayer import *


class Draw(gl.Contract):
    winner: u256

    def __init__(self):
        self.winner = u256(0)

    @gl.public.write
    def draw(self, n: int) -> int:
        w = random.randrange(int(n))
        self.winner = u256(w)
        return w
