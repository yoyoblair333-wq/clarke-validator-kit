"""A minimal stand-in for the `genlayer` SDK so the built contract runs under plain CPython.

NOT GenVM: storage is plain Python objects, there is no consensus (the leader function runs once
and the validator function is then called on its result, so pa_agree is exercised), and a
UserError rolls back by restoring a deep copy. It exists to test the rules offline; the real GenVM
run is the studionet demo (scripts/live_run.py)."""
import copy
import importlib.util
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]


class UserError(Exception):
    pass


class Return:
    def __init__(self, v):
        self.calldata = v


class _Addr:
    def __init__(self, h):
        self.as_hex = h


class _Msg:
    sender_address = _Addr("0x" + "11" * 20)
    contract_address = _Addr("0x" + "cc" * 20)
    chain_id = 61999


def _pass(f):
    return f


class _Public:
    write = staticmethod(_pass)
    view = staticmethod(_pass)


class Contract:
    pass


class TreeMap(dict):
    def __class_getitem__(cls, item):
        return cls


class DynArray(list):
    def __class_getitem__(cls, item):
        return cls


LLM = {"fn": None, "calls": 0}


def _exec_prompt(prompt, response_format=None):
    LLM["calls"] += 1
    return LLM["fn"](prompt)


def _run_nondet_unsafe(leader, validator):
    v = leader()
    if not validator(Return(v)):
        raise UserError("validators disagree (shim)")
    return v


gl = types.SimpleNamespace(
    Contract=Contract, public=_Public, message=_Msg, message_raw={"datetime": "2026-12-04T00:00:00.000Z"},
    vm=types.SimpleNamespace(UserError=UserError, Return=Return, run_nondet_unsafe=_run_nondet_unsafe),
    nondet=types.SimpleNamespace(exec_prompt=_exec_prompt),
)


def load(path=ROOT / "contracts" / "pq_agent_registry.py"):
    mod = types.ModuleType("genlayer")
    mod.gl, mod.TreeMap, mod.DynArray, mod.u256 = gl, TreeMap, DynArray, int
    mod.__all__ = ["gl", "TreeMap", "DynArray", "u256"]
    sys.modules["genlayer"] = mod
    spec = importlib.util.spec_from_file_location("pq_agent_registry_built", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Harness:
    """Deploy + call with rollback-on-UserError, like a reverted transaction."""

    def __init__(self, registry: str, network: str, agent_registry: str, agents_json: str, sender: str):
        self.m = load()
        _Msg.contract_address = _Addr(registry)
        _Msg.sender_address = _Addr(sender)
        self.c = self.m.PQAgentRegistry.__new__(self.m.PQAgentRegistry)
        for k in ("agents", "bindings", "key_owner", "leaves", "policy_seen"):
            setattr(self.c, k, TreeMap())
        self.c.anchors, self.c.disputes = DynArray(), DynArray()
        self.c.__init__(network, agent_registry, agents_json)

    def call(self, method, args):
        snap = copy.deepcopy(self.c.__dict__)
        try:
            return getattr(self.c, method)(*args)
        except UserError:
            self.c.__dict__.clear()
            self.c.__dict__.update(snap)
            raise
