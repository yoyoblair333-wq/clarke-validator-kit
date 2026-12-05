# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Ratings(gl.Contract):
    total: u32
    votes: u32

    def __init__(self):
        pass

    @gl.public.write
    def rate(self, stars: int) -> None:
        if not 1 <= stars <= 5:
            raise gl.vm.UserError("stars must be between 1 and 5")
        self.total += stars
        self.votes += 1

    @gl.public.view
    def total_stars(self) -> int:
        return self.total
