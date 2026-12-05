# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""INVALID_PACKAGE fixed twin: the same contract with the runner header as its first line."""
from genlayer import *


class Plain(gl.Contract):
    n: u256

    def __init__(self):
        self.n = u256(1)
