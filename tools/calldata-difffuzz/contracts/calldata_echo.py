# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
CalldataEcho - shows exactly what a GenVM Python contract received after the node decoded calldata.

    s(x: str)    -> [len, [code points]]           what string arrived
    m(x: dict)   -> [[key, [code points]], ...]    which keys arrived, in which order
    depth(x: list) -> int                          nesting depth that arrived
    mv(x: bytes) -> [memoryview(x), "after"]       how the std encoder writes a memoryview result
    put(x: str)  (write) stores the code points    the same through a transaction
    last()       -> str

Read-only except `put`. Built for tools/calldata-difffuzz (clarke-validator-kit).
"""

from genlayer import *


class CalldataEcho(gl.Contract):
    last_put: str
    puts: u256

    def __init__(self):
        self.last_put = ""
        self.puts = u256(0)

    @gl.public.view
    def s(self, x: str) -> list:
        return [len(x), [ord(c) for c in x]]

    @gl.public.view
    def m(self, x: dict) -> list:
        return [[k, [ord(c) for c in k]] for k in x]

    @gl.public.view
    def depth(self, x: list) -> int:
        d = 0
        cur = x
        while isinstance(cur, (list, dict)) and len(cur) > 0:
            d += 1
            cur = cur[0] if isinstance(cur, list) else next(iter(cur.values()))
        return d + (1 if isinstance(cur, (list, dict)) else 0)

    @gl.public.view
    def mv(self, x: bytes) -> list:
        return [memoryview(x), "after"]

    @gl.public.write
    def put(self, x: str) -> None:
        self.last_put = ",".join(str(ord(c)) for c in x)
        self.puts = u256(int(self.puts) + 1)

    @gl.public.view
    def last(self) -> str:
        return self.last_put
