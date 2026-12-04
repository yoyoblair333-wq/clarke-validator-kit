# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: FLOAT_TEXT. Deterministic on one interpreter (GenVM uses softfloat), so a
# perturbation replay does NOT flag it; the risk is a change of float formatting or math between builds.
from genlayer import *


class Ratio(gl.Contract):
    shown: str

    def __init__(self):
        self.shown = ""

    @gl.public.write
    def ratio(self, a: int, b: int) -> str:
        self.shown = f"{a / b:.6f}|{(a / b) ** 0.5}"
        return self.shown

    @gl.public.write
    def ratio_safe(self, a: int, b: int) -> str:
        q = (int(a) * 10**6) // int(b)                       # fix: integer fixed-point
        self.shown = f"{q // 10**6}.{q % 10**6:06d}"
        return self.shown
