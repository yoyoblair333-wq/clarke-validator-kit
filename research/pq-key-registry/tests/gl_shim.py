"""A minimal stand-in for the `genlayer` SDK so the contract's logic runs under plain CPython.

It is NOT GenVM: storage is a dict, there is no consensus, and a UserError rolls back by restoring
a deep copy. It exists to unit-test the registry's rules offline; the real GenVM run is the
studionet demo (scripts/live_demo.py).
"""
import copy
import sys
import types


class UserError(Exception):
    pass


class _Addr:
    def __init__(self, h):
        self.as_hex = h


class _Msg:
    sender_address = _Addr("0x" + "00" * 20)
    contract_address = _Addr("0x" + "cc" * 20)
    chain_id = 61999


def _passthrough(f):
    return f


class _Public:
    write = staticmethod(_passthrough)
    view = staticmethod(_passthrough)


class Contract:
    pass


class TreeMap(dict):
    def __class_getitem__(cls, item):
        return cls


gl = types.SimpleNamespace(
    Contract=Contract,
    public=_Public,
    message=_Msg,
    message_raw={"datetime": "2026-12-04T00:00:00.000Z"},
    vm=types.SimpleNamespace(UserError=UserError),
)


def u256(x):
    return int(x)


def install():
    mod = types.ModuleType("genlayer")
    mod.gl = gl
    mod.u256 = u256
    mod.TreeMap = TreeMap
    mod.__all__ = ["gl", "u256", "TreeMap"]
    sys.modules["genlayer"] = mod
    return mod


def load_contract(path):
    install()
    src = open(path, encoding="utf-8").read()
    ns = {"__name__": "pq_key_registry_under_test"}
    exec(compile(src, path, "exec"), ns)
    return ns


class Harness:
    """Instantiate the contract and call methods as a given sender, with rollback on UserError."""

    MAPS = ("validators", "keys", "lms_used")

    def __init__(self, ns, deployer, validators_json, registry="0x" + "cc" * 20, chain_id=61999):
        self.ns = ns
        _Msg.contract_address = _Addr(registry)
        _Msg.chain_id = chain_id
        cls = ns["PQKeyRegistry"]
        self.c = cls.__new__(cls)
        for m in self.MAPS:
            setattr(self.c, m, TreeMap())
        self.call(deployer, "__init__", validators_json)

    def call(self, sender, method, *args):
        _Msg.sender_address = _Addr(sender)
        snap = {k: copy.deepcopy(v) for k, v in vars(self.c).items()}
        try:
            return getattr(self.c, method)(*args)
        except UserError:
            for k, v in snap.items():
                setattr(self.c, k, v)
            raise

    def view(self, method, *args):
        return getattr(self.c, method)(*args)
