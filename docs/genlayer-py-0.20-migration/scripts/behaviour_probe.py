"""Behaviour probe: run the same inputs through the installed genlayer_py and record what comes out.

    v19/bin/python -I scripts/behaviour_probe.py data/probe_0.19.2.json
    v20/bin/python -I scripts/behaviour_probe.py data/probe_0.20.0rc1.json

Then scripts/behaviour_diff.py compares the two files. This finds changes that `inspect` cannot
see: the bytes `encode` produces, the Python type `decode` returns, the exception raised,
the calldata object a method call becomes, and the chain preset fields.
No network access.
"""
import dataclasses
import importlib.metadata
import json
import sys

from genlayer_py.abi import calldata
from genlayer_py.types import CalldataAddress


@dataclasses.dataclass
class Point:
    x: int
    y: int


ADDR = CalldataAddress(bytes(range(20)))

CORPUS = {
    "none": None, "true": True, "false": False, "zero": 0, "one": 1, "neg_one": -1, "big": 2 ** 200,
    "neg_big": -(2 ** 200), "str_empty": "", "str_ascii": "hello", "str_utf8": "café 中",
    "bytes_empty": b"", "bytes": b"\x00\x01\xff", "bytearray": bytearray(b"\x00\x01\xff"),
    "memoryview": memoryview(b"\x00\x01\xff"), "address": ADDR, "list": [1, "a", None],
    "tuple": (1, 2), "nested": {"b": [1, {"c": b"x"}], "a": True}, "dict_unsorted": {"z": 1, "a": 2, "m": 3},
    "dataclass": Point(1, 2), "float": 1.5, "set": {1}, "dict_int_key": {1: 2}, "type_obj": Point,
}


def tname(v):
    return type(v).__name__


def norm(v):
    """JSON-safe description of a decoded value, keeping the Python type of every node."""
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"t": tname(v), "hex": bytes(v).hex()}
    if isinstance(v, CalldataAddress):
        return {"t": "CalldataAddress", "hex": bytes(v.as_bytes).hex()}
    if isinstance(v, dict):
        return {"t": "dict", "items": {k: norm(x) for k, x in v.items()}}
    if isinstance(v, (list, tuple)):
        return {"t": tname(v), "items": [norm(x) for x in v]}
    return {"t": tname(v), "repr": repr(v)}


def attempt(fn):
    try:
        return {"ok": True, "value": fn()}
    except Exception as e:  # recorded with full class lineage
        return {"ok": False, "exc": type(e).__name__,
                "mro": [c.__name__ for c in type(e).__mro__ if c not in (object, BaseException)],
                "msg": str(e)[:160]}


def main(dest):
    out = {"version": importlib.metadata.version("genlayer-py"), "encode": {}, "roundtrip": {}, "to_str": {},
           "calls": {}, "presets": {}}
    for name, v in CORPUS.items():
        out["encode"][name] = attempt(lambda v=v: calldata.encode(v).hex())
        out["roundtrip"][name] = attempt(lambda v=v: norm(calldata.decode(calldata.encode(v))))
        out["to_str"][name] = attempt(lambda v=v: calldata.to_str(v))
    # keyword-argument calls that a positional-only change breaks
    out["calls"]["encode(x=1)"] = attempt(lambda: calldata.encode(x=1).hex())
    out["calls"]["decode(mem0=...)"] = attempt(lambda: norm(calldata.decode(mem0=calldata.encode(1))))
    out["calls"]["to_str(d=1)"] = attempt(lambda: calldata.to_str(d=1))
    out["calls"]["decode(bad)"] = attempt(lambda: calldata.decode(b"\xff\xff"))
    # how a method call is framed (the "method" -> "" key change)
    from genlayer_py.contracts.utils import make_calldata_object
    obj = make_calldata_object("set", [1], {"k": "v"})
    out["calls"]["make_calldata_object"] = {"ok": True, "value": {"keys": sorted(obj),
                                                                   "bytes": calldata.encode(obj).hex()}}
    # chain presets
    import genlayer_py.chains as chains
    for pname in ["localnet", "studionet", "testnet_asimov", "testnet_bradbury", "testnet_clarke"]:
        p = getattr(chains, pname, None)
        if p is None:
            out["presets"][pname] = None
            continue
        rec = {"id": p.id, "name": getattr(p, "name", None),
               "rpc": list(getattr(p, "rpc_urls", {}).get("default", {}).get("http", []))}
        for attr in sorted(dir(p)):
            if attr.endswith("_contract"):
                c = getattr(p, attr)
                rec[attr] = (c or {}).get("address") if isinstance(c, dict) else getattr(c, "address", None)
        out["presets"][pname] = rec
    json.dump(out, open(dest, "w"), indent=1, sort_keys=True, default=str)
    print("probe", out["version"], "->", dest)


if __name__ == "__main__":
    main(sys.argv[1])
