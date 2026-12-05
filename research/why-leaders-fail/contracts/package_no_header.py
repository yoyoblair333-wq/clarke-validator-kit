"""INVALID_PACKAGE reproducer: the runner header line is missing, so GenVM cannot pick a runner."""
from genlayer import *


class Plain(gl.Contract):
    n: u256

    def __init__(self):
        self.n = u256(1)
