"""Dump the public surface of the installed genlayer-py: client methods, chains, top-level names.
Usage: /path/to/venv/bin/python py_surface.py > data/genlayer_py_<ver>_surface.json"""
import inspect, json, importlib.metadata as md
import genlayer_py as g
from genlayer_py import chains as ch
out = {"version": md.version("genlayer-py"), "exports": sorted(n for n in dir(g) if not n.startswith("_")), "chains": {}}
for n in dir(ch):
    c = getattr(ch, n)
    if hasattr(c, "id") and hasattr(c, "rpc_urls"):
        out["chains"][n] = {"id": c.id, "name": getattr(c, "name", None), "rpc": str(c.rpc_urls)}
# Inspect the client class, not an instance, so nothing is sent over the network.
from genlayer_py.client import GenLayerClient
names = set()
for klass in GenLayerClient.__mro__:
    for n, v in vars(klass).items():
        if not n.startswith("_") and (inspect.isfunction(v) or isinstance(v, (staticmethod, classmethod))):
            names.add(n)
out["clientMethods"] = sorted(names)
print(json.dumps(out, indent=1))
