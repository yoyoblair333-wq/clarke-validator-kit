# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 21-23: overflow, division, keccak256."""
import hashlib

from genlayer import *


class Numbers(gl.Contract):
    stored: u256

    def __init__(self):
        pass

    # --8<-- [start:p21-overflow]
    @gl.public.view
    def add_in_memory(self, a: u256, b: u256) -> int:
        return a + b  # a plain Python int: no wrap, no revert

    @gl.public.write
    def store_sum(self, a: u256, b: u256) -> None:
        self.stored = a + b  # the range is checked here, when the value is stored

    @gl.public.view
    def echo_u8(self, x: u8) -> int:
        return x  # arguments are not range-checked
    # --8<-- [end:p21-overflow]

    @gl.public.view
    def get_stored(self) -> int:
        return self.stored

    # --8<-- [start:p22-division]
    @gl.public.view
    def div_floor(self, a: int, b: int) -> int:
        return a // b  # rounds toward minus infinity: -7 // 2 == -4

    @gl.public.view
    def div_like_solidity(self, a: int, b: int) -> int:
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b >= 0) else -q  # rounds toward zero: -3

    @gl.public.view
    def mod_floor(self, a: int, b: int) -> int:
        return a % b  # takes the sign of b: -7 % 2 == 1

    @gl.public.view
    def div_true(self, a: int, b: int) -> int:
        return a / b  # a float, which a contract cannot return
    # --8<-- [end:p22-division]

    # --8<-- [start:p23-keccak]
    @gl.public.view
    def hashes(self, text: str) -> dict:
        data = text.encode("utf-8")
        return {
            "keccak256": Keccak256(data).digest().hex(),       # same as Solidity keccak256
            "sha3_256": hashlib.sha3_256(data).hexdigest(),    # NIST SHA3: a different hash
        }
    # --8<-- [end:p23-keccak]
