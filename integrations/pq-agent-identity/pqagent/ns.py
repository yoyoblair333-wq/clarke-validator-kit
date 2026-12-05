"""Load the contract's pure blocks (glshield, cmpguard, pqreg LMS + secp, pqagent_core) into one
namespace, from the SAME text build.py inlines, so what is tested offline is what runs in GenVM."""
import importlib.util
import pathlib
import types

HERE = pathlib.Path(__file__).resolve().parents[1]
_NS = None


def core() -> types.SimpleNamespace:
    global _NS
    if _NS is None:
        spec = importlib.util.spec_from_file_location("pqagent_build", HERE / "build.py")
        b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(b)
        g = {"__name__": "pqagent_core_ns"}
        for mark in ("# @@GLSHIELD@@", "# @@CMPGUARD@@", "# @@PQREG_LMS@@", "# @@PQREG_SECP@@", "# @@PQAGENT_CORE@@"):
            exec(compile(b.parts()[mark], mark, "exec"), g)
        _NS = types.SimpleNamespace(**{k: v for k, v in g.items() if not k.startswith("__")})
    return _NS
