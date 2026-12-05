# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import datetime
import time

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> bool:
        return abs(time.time() - datetime.datetime.now().timestamp()) < 5

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
