"""Offline loader: glshield + tvcheck in one namespace, exactly as build.py inlines them into the contract."""
import pathlib
import types

HERE = pathlib.Path(__file__).resolve().parent
KIT = HERE.parents[1]
GLSHIELD = KIT / "integrations" / "glshield" / "glshield.py"
GLGIT = KIT / "integrations" / "glgit" / "glgit.py"
TVCHECK = HERE / "tvcheck.py"


def load() -> types.ModuleType:
    m = types.ModuleType("tv")
    code = GLSHIELD.read_text() + "\n" + TVCHECK.read_text()
    exec(compile(code, str(TVCHECK), "exec"), m.__dict__)
    return m


tv = load()
