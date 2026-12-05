# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""B2: a parameter named platform is not the platform module"""
from genlayer import *

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.view
    def f(self, platform: str) -> str:
        return platform.strip().lower()
