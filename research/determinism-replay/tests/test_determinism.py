"""Tests for the determinism-replay study: harness fidelity, hazard reproducers, scanner rules.

All offline. The harness runs the real genlayer-test direct-mode SDK (GenVM v0.2.16 release, cached in
~/.cache/gltest-direct) in a subprocess per run so PYTHONHASHSEED can differ between runs.
"""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
CONTRACTS = ROOT / "contracts"
sys.path.insert(0, str(SCRIPTS))

from scan import scan_source  # noqa: E402
from replay_worker import StudioState, state_hash  # noqa: E402
from genlayer_py.abi import calldata  # noqa: E402

CONTRACT_ADDR = "0x" + "c0" * 20
SENDER = "0x" + "5e" * 20
TS = "2026-12-03T12:00:00.123456+00:00"


def run(source, txs, seed="0", perturb=None, dump=False):
    env = {**os.environ, "PYTHONHASHSEED": seed}
    if dump:
        env["REPLAY_DUMP_STATE"] = "1"
    job = {"source": source, "txs": txs, "sdk": "v0.2.16", "perturb": perturb or {}}
    p = subprocess.run([sys.executable, str(SCRIPTS / "replay_worker.py")], input=json.dumps(job),
                       capture_output=True, text=True, env=env, timeout=300)
    out = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
    assert out, p.stderr[-2000:]
    return out


def tx(kind, args, method=None, pre=None, h="0x01"):
    cd = {"args": args}
    if method:
        cd[""] = method
    return {"hash": h, "type": kind, "from": SENDER, "to": CONTRACT_ADDR, "created_at": TS, "value": 0,
            "calldata": base64.b64encode(calldata.encode(cd)).decode(), "pre_state": pre or {}, "pre_balance": 0,
            "leader": {"result": "AA==", "eq_outputs": {}, "contract_state_hash": None}}


def deploy_and_call(name, method, args, seed="0", perturb=None):
    src = (CONTRACTS / name).read_text()
    d = run(src, [tx(1, [])], dump=True)[0]
    assert d["status"] == "ran", d
    c = run(src, [tx(2, args, method, pre=d["post_state"], h="0x02")], seed=seed, perturb=perturb, dump=True)[0]
    assert c["status"] == "ran", c
    return c


# ---------- harness fidelity on real studionet transactions ----------

def test_replay_reproduces_recorded_studionet_transactions_exactly():
    fx = json.loads((ROOT / "tests" / "fixtures" / "fxoracle_txs.json").read_text())["txs"]
    dep = fx[0]
    src = base64.b64decode(dep["code_b64"]).decode()
    out = {o["hash"]: o for o in run(src, fx)}
    assert len(out) == 3
    for t in fx:
        o = out[t["hash"]]
        assert o["status"] == "ran", o
        assert o["result_match"], o            # byte-identical result (return value or rollback text)
        assert o["state_match"], o             # Studio's sha256 contract_state_hash reproduced
        assert o["nondet_used"] == o["nondet_recorded"]
    assert out[fx[2]["hash"]]["result_code"] == 1   # the refused call rolled back with a UserError


def test_studio_state_semantics():
    s = StudioState({})
    s.do_write(b"\x01" * 32, 0, b"\x07" * 8)
    assert len(s.data[b"\x01" * 32]) == 32            # 32-byte page granularity
    s.do_write(b"\x02" * 32, 0, b"")
    assert b"\x02" * 32 not in s.data                 # empty writes create nothing
    assert s.do_read(b"\x03" * 32, 4, 4) == b"\x00" * 4
    assert b"\x03" * 32 not in s.data                 # reads never create slots
    assert state_hash({}) is None


# ---------- hazard reproducers: confirmed by an actual replay mismatch ----------

WORDS = ["apple", "banana", "cherry", "date", "elderberry", "fig", "grape", "kiwi", "lemon", "mango"]


def test_set_order_changes_with_string_hash():
    a = deploy_and_call("set_order.py", "add", [WORDS], seed="1")
    b = deploy_and_call("set_order.py", "add", [WORDS], seed="2")
    assert a["result_sha"] != b["result_sha"] and a["state_hash"] != b["state_hash"]
    sa = deploy_and_call("set_order.py", "add_safe", [WORDS], seed="1")
    sb = deploy_and_call("set_order.py", "add_safe", [WORDS], seed="2")
    assert sa["result_sha"] == sb["result_sha"] and sa["state_hash"] == sb["state_hash"]


def test_builtin_hash_changes_with_string_hash():
    names = ["alice", "bob", "carol", "dave", "erin", "frank"]
    diffs = 0
    for n in names:
        a = deploy_and_call("builtin_hash.py", "bucket", [n], seed="1")
        b = deploy_and_call("builtin_hash.py", "bucket", [n], seed="2")
        diffs += a["result_sha"] != b["result_sha"]
        sa = deploy_and_call("builtin_hash.py", "bucket_safe", [n], seed="1")
        sb = deploy_and_call("builtin_hash.py", "bucket_safe", [n], seed="2")
        assert sa["result_sha"] == sb["result_sha"]
    assert diffs >= 4   # 16 buckets: two independent seeds collide with probability 1/16 per name


def test_wall_clock_is_the_transaction_datetime():
    a = deploy_and_call("wall_clock.py", "stamp", [])
    b = deploy_and_call("wall_clock.py", "stamp", [], perturb={"clock_shift_s": 37})
    assert a["result_sha"] != b["result_sha"]
    assert bytes.fromhex(a["local_head"])[3:].decode().startswith("2026-12-03T12:00:00.123456")


def test_random_changes_with_seed():
    a = deploy_and_call("random_draw.py", "draw", [10**12], perturb={"random_seed": 1})
    b = deploy_and_call("random_draw.py", "draw", [10**12], perturb={"random_seed": 2})
    assert a["result_sha"] != b["result_sha"]


def test_float_and_exception_text_are_stable_on_one_interpreter():
    # Not confirmable by perturbation: these only move when the interpreter build changes.
    for seed in ("1", "2"):
        f = deploy_and_call("float_text.py", "ratio", [1, 3], seed=seed)
        e = deploy_and_call("exception_text.py", "parse", ["x1"], seed=seed)
        assert f["status"] == e["status"] == "ran"
    assert deploy_and_call("float_text.py", "ratio", [1, 3], seed="1")["result_sha"] == \
        deploy_and_call("float_text.py", "ratio", [1, 3], seed="2")["result_sha"]


def test_object_repr_embeds_an_address():
    a = deploy_and_call("object_identity.py", "remember", ["x"])
    text = bytes.fromhex(a["local_head"])
    assert b"object at 0x" in text


# ---------- scanner ----------

@pytest.mark.parametrize("name,rule", [
    ("set_order.py", "SET_ORDER"), ("builtin_hash.py", "BUILTIN_HASH"), ("wall_clock.py", "WALL_CLOCK"),
    ("object_identity.py", "OBJECT_ID"), ("object_identity.py", "DEFAULT_REPR"), ("random_draw.py", "RANDOM"),
    ("float_text.py", "FLOAT_TEXT"), ("exception_text.py", "EXC_TEXT"),
])
def test_scanner_flags_each_reproducer(name, rule):
    hits = scan_source((CONTRACTS / name).read_text())["hits"]
    assert rule in {h["rule"] for h in hits}


def test_scanner_ignores_safe_forms_and_nondet_blocks():
    src = '''
import random, datetime
from genlayer import *
class C(gl.Contract):
    x: str
    @gl.public.write
    def f(self, words: list[str]) -> str:
        s = set(words)
        self.x = ",".join(sorted(s))
        for w in sorted(s):
            pass
        def leader():
            return str(random.random()) + datetime.datetime.now().isoformat() + ",".join(set(words))
        return gl.eq_principle.strict_eq(leader)
'''
    r = scan_source(src)
    assert r["hits"] == []
    assert {h["rule"] for h in r["nondet_hits"]} >= {"RANDOM", "WALL_CLOCK", "SET_ORDER"}


def test_scanner_set_algebra_and_keys():
    src = '''
def f(a: dict, b: dict):
    out = []
    for k in a.keys() & b.keys():
        out.append(k)
    return list({1, 2} | {3})
'''
    rules = [h["rule"] for h in scan_source(src)["hits"]]
    assert rules.count("SET_ORDER") == 2


# ---------- GenVM's own golden outputs vs a standard-CPython replay ----------
# genlayerlabs/genvm @ abb71bf, tests/cases/stable/agentic/wasi/{set_order,hash_random}/*.stdout:
# inside GenVM, CPython uses an unsalted 32-bit FNV string hash, so these values are fixed.
GENVM_SET_ORDER = ['grape', 'fig', 'cherry', 'date', 'apple', 'elderberry', 'banana']
GENVM_HASH_HELLO = 1674927396


def test_host_cpython_disagrees_with_genvm_on_set_order_and_hash():
    code = ("import sys; s={'apple','banana','cherry','date','elderberry','fig','grape'}; "
            "print(list(s)==%r, hash('hello')==%d, sys.hash_info.algorithm)" % (GENVM_SET_ORDER, GENVM_HASH_HELLO))
    rows = []
    for seed in ("0", "1", "2", "3", "4"):
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env={**os.environ, "PYTHONHASHSEED": seed})
        rows.append(p.stdout.split())
    assert all(r[1] == "False" for r in rows)            # hash('hello') never equals GenVM's FNV-32 value
    assert sum(r[0] == "False" for r in rows) >= 4         # set order differs from GenVM's for (nearly) every seed
    assert rows[0][2] != "fnv"
