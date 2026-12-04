from __future__ import annotations
import sys, typing
class Box[S: int]:
    items: list[S]
try:
    typing.get_type_hints(Box)
    print(sys.version.split()[0], "OK")
except NameError as e:
    print(sys.version.split()[0], "NameError:", e)
