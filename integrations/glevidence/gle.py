"""Offline import of glevidence with the vendored glshield, for tools and tests (outside GenVM).

    import gle
    gle.gle_canonical(body, "application/json", {"profile": "json", "drop": ["generationtime_ms"]})

Contracts do not import this: build.py pastes the same two files into each contract.
"""
import pathlib

_HERE = pathlib.Path(__file__).resolve().parent
for _f in (_HERE / "vendor" / "glshield.py", _HERE / "glevidence.py"):
    exec(compile(_f.read_text(), str(_f), "exec"), globals())
