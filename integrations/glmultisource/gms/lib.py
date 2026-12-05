"""Offline import of the contract library (vendored glshield + glevidence + glmultisource.py), exactly the
text build.py pastes into the contract. `from gms.lib import gms; gms.gms_cutoff("2025-06-30")`."""
import pathlib
import types

_ROOT = pathlib.Path(__file__).resolve().parents[1]
gms = types.ModuleType("gms_contract_lib")
for _f in ("vendor/glshield.py", "vendor/glevidence.py", "glmultisource.py"):
    exec(compile((_ROOT / _f).read_text(), str(_ROOT / _f), "exec"), gms.__dict__)
