"""Replay finalized studionet transactions of ONE contract source in the genlayer-test direct-mode GenVM SDK.

Reads a JSON job on stdin: {"source": str, "sdk": "v0.2.16", "txs": [trimmed tx records], "perturb": {...}}
Writes one JSON line per transaction on stdout.

For each transaction the worker
  1. loads the contract's exact pre-execution storage (the transaction's contract snapshot, slot by slot),
  2. builds the message GenVM saw (sender, contract address, value, chain id 61999, tx datetime, is_init),
  3. replaces every non-deterministic block (gl.vm.run_nondet / run_nondet_unsafe / their .lazy forms and
     the raw RunNondet host call) with the leader's recorded eq_outputs, in order,
  4. dispatches the call the way GenVM's runner does (Root.get().get_contract_instance, lock_default on deploy),
  5. encodes the outcome as GenVM does (0x00+calldata / 0x01+UserError text / 0x02 VM error),
  6. rebuilds Studio's post-state dict {base64(slot): base64(bytes)} and hashes it exactly as Studio does
     (sha256 over json.dumps(sort_keys=True, separators=(",", ":"))), rolling back on error.
It then reports whether the result bytes and the state hash reproduce the leader's.

"perturb" is used only for hazard confirmation: {"clock_shift_s": int} moves datetime.now()/time.time()
away from the tx datetime; {"random_seed": int} reseeds the random module. PYTHONHASHSEED is set by the parent.
"""
import base64
import contextlib
import hashlib
import io
import json
import os
import random
import sys
import tempfile
import time
import traceback
from pathlib import Path

CODE_SLOT = hashlib.sha3_256(b"\x00" * 32 + (1).to_bytes(4, "little")).digest()  # Root.code sits at offset 1 in the deployed ABI (matches the "4a4j..." slot seen in every studionet snapshot)


PAGE = 32
KNOWN_RUNNERS = {"v0.2.16": {"132536jbnxkd1axfxg5rpfr5b60cr11adm2y4r90hgn0l59qsp9w", "15qfivjvy80800rh998pcxmd2m8va1wq2qzqhz850n8ggcr4i9q0",
                             "1j12s63yfjpva9ik2xgnffgrs6v44y1f52jvj9w7xvdn7qckd379", "1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"}}


class Unsupported(Exception):
    pass


class StudioState:
    """Storage with Studio's exact semantics: reads never create or extend slots; writes zero-extend."""

    def __init__(self, pre):
        self.data = {base64.b64decode(k): bytearray(base64.b64decode(v)) for k, v in (pre or {}).items()}
        self.keys = {base64.b64decode(k): k for k in (pre or {})}

    def get_store_slot(self, slot_id):  # not used by the WASI path, kept for API compatibility
        raise Unsupported("direct slot access")

    def do_read(self, slot, off, length):
        mem = self.data.get(bytes(slot), b"")
        out = bytearray(length)
        avail = len(mem) - off
        if avail > 0:
            out[:min(avail, length)] = mem[off:off + length]
        return bytes(out)

    def do_write(self, slot, off, what):
        # GenVM hands the host whole 32-byte pages, so a slot's stored length is rounded up to a
        # multiple of 32 (observed on every studionet snapshot; e.g. an 8-byte write is stored as 32 bytes).
        what = bytes(what)
        if not what:  # an empty write never reaches the host (no page touched), so it creates no slot
            return
        slot = bytes(slot)
        mem = self.data.setdefault(slot, bytearray())
        end = -(-(off + len(what)) // PAGE) * PAGE
        if len(mem) < end:
            mem.extend(b"\x00" * (end - len(mem)))
        mem[off:off + len(what)] = what

    def as_studio(self):
        return {base64.b64encode(k).decode("ascii"): base64.b64encode(bytes(v)).decode("utf-8") for k, v in self.data.items()}


def state_hash(state):
    if not state:
        return None
    return hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def replay_one(src_path, tx, sdk, perturb):
    from gltest.direct import wasi_mock
    from gltest.direct.vm import VMContext
    from gltest.direct import loader

    vm = VMContext()
    vm._trace_enabled = False
    sender = bytes.fromhex(tx["from"][2:]) if tx.get("from") else b"\x00" * 20
    vm._sender = sender
    vm._origin = sender
    vm._contract_address = bytes.fromhex(tx["to"][2:])
    vm._value = int(tx.get("value") or 0)
    vm._chain_id = 61999
    ts = tx["created_at"]
    shift = int(perturb.get("clock_shift_s", 0))
    if shift:
        import datetime as _d
        ts = (_d.datetime.fromisoformat(ts) + _d.timedelta(seconds=shift)).isoformat()
    vm._datetime = ts
    state = StudioState(tx.get("pre_state"))
    vm._storage = state
    vm._balances[vm._contract_address] = int(tx.get("pre_balance") or 0)
    is_deploy = tx["type"] == 1
    raw_cd = base64.b64decode(tx.get("calldata") or "")
    eq = tx["leader"].get("eq_outputs") or {}
    recorded = [base64.b64decode(eq[k]) for k in sorted(eq, key=int)]
    used = {"n": 0, "messages": 0}

    def next_recorded():
        if used["n"] >= len(recorded):
            raise Unsupported(f"replay asked for nondet block #{used['n']} but the leader recorded {len(recorded)}")
        r = recorded[used["n"]]
        used["n"] += 1
        return r

    def hook(_vm, request):
        for op in ("PostMessage", "DeployContract", "EmitEvent", "EthSend", "EthCall"):
            if op in request:
                if op == "EthCall":
                    raise Unsupported("EVM read")
                used["messages"] += 1
                return {"ok": None}
        if "CallContract" in request:
            raise Unsupported("cross-contract read")
        return None

    vm._gl_call_hook = hook
    orig_handle = wasi_mock._handle_run_nondet
    wasi_mock._handle_run_nondet = lambda _vm, data: next_recorded()

    t0 = time.time()
    _rec = base64.b64decode(tx["leader"].get("result") or "")
    out = {"hash": tx["hash"], "recorded_code": _rec[0] if _rec else None,
           "recorded_head": _rec[:60].decode("utf-8", "replace")}
    hdr = open(src_path).read(600)
    import re as _re
    m = _re.search(r"py-genlayer:([0-9a-z]+)", hdr)
    if m and m.group(1) not in KNOWN_RUNNERS.get(sdk, set()):
        out.update(status="unsupported", reason=f"runner py-genlayer:{m.group(1)[:8]}... is not in the GenVM {sdk} release used for replay")
        return out
    tmp_time = time.time
    if True:
        epoch = __import__("datetime").datetime.fromisoformat(ts).timestamp()
        time.time = lambda: epoch  # GenVM gives the contract the transaction's datetime, not the wall clock
    if "random_seed" in perturb:
        random.seed(perturb["random_seed"])
    try:
        with vm.activate():
            wasi_mock.set_vm(vm)
            sys.modules["_genlayer_wasi"] = wasi_mock
            from gltest.direct.sdk_loader import setup_sdk_paths
            setup_sdk_paths(Path(src_path), sdk)
            msg = {
                "contract_address": None, "sender_address": None, "origin_address": None, "stack": [],
                "value": vm._value, "datetime": vm._datetime, "is_init": is_deploy, "chain_id": vm._chain_id,
                "entry_kind": 0, "entry_data": raw_cd, "entry_stage_data": None,
            }
            from genlayer.py import calldata
            from genlayer.py.types import Address
            msg["contract_address"] = Address(vm._contract_address)
            msg["sender_address"] = Address(sender)
            msg["origin_address"] = Address(sender)
            fd, p = tempfile.mkstemp()
            os.write(fd, calldata.encode(msg))
            os.lseek(fd, 0, 0)
            vm._original_stdin_fd = os.dup(0)
            os.dup2(fd, 0)
            os.close(fd)
            os.unlink(p)
            loader._patch_get_type_hints_for_pep695()
            import genlayer.gl.vm as gl_vm

            def _rn(leader_fn, validator_fn, /, **kw):
                return gl_vm._decode_sub_vm_result(next_recorded())

            from genlayer.py.types import Lazy
            _rn.lazy = lambda l, v, /, **kw: Lazy(lambda: _rn(l, v))
            gl_vm.run_nondet = _rn
            gl_vm.run_nondet_unsafe = _rn
            if hasattr(gl_vm, "run_nondet_default"):
                gl_vm.run_nondet_default = _rn
            gl_vm._direct_mode_patched = True
            if is_deploy:
                code = base64.b64decode(tx["code_b64"])
                state.do_write(CODE_SLOT, 0, len(code).to_bytes(4, "little") + code)
            module = loader._load_module(Path(src_path))
            from genlayer.gl.genvm_contracts import __known_contract__ as C
            if C is None:
                raise Unsupported("no contract class registered")
            import genlayer as gl_std
            root = gl_std.gl.storage.Root.get()
            cd = calldata.decode(raw_cd)
            if is_deploy:
                root.lock_default()
                meth = C.__init__
                pre_init_state = state.as_studio()
            else:
                name = cd.get("method", cd.get("", ""))  # newer clients put the method under the "" key
                if not name or name.startswith("_"):
                    raise Unsupported(f"special entry {name!r}")
                meth = getattr(C, name, None)
                if meth is None:
                    raise Unsupported("undefined-method handler")
            inst = root.get_contract_instance(C)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    ret = meth(inst, *cd.get("args", []), **cd.get("kwargs", {}))
                result = b"\x00" + calldata.encode(None if is_deploy else ret)
                ok = True
            except gl_vm.UserError as e:
                result = b"\x01" + e.message.encode()
                ok = False
            except Unsupported:
                raise
            except Exception as e:  # uncaught Python exception: GenVM records the VM error "exit_code 1"
                result = b"\x02exit_code 1"
                out["state_hash_at_exception"] = state_hash(state.as_studio())
                out["local_exception"] = f"{type(e).__name__}: {e}"[:200]
                ok = False
    except Unsupported as e:
        out.update(status="unsupported", reason=str(e)[:200])
        return out
    except Exception as e:
        out.update(status="harness_error", reason=(f"{type(e).__name__}: {e}")[:300],
                   tb=traceback.format_exc()[-600:])
        return out
    finally:
        wasi_mock._handle_run_nondet = orig_handle
        time.time = tmp_time
    post = state.as_studio() if ok else (tx.get("pre_state") or {})
    if not ok and is_deploy:
        # a failed deploy is not rolled back to nothing: the code slot and the locked-slot list, written
        # before __init__ runs, stay (reproduces the stored hash of every failed deploy in the sample)
        # A deploy that ends in a VM error keeps what was written before the crash; one that raises
        # UserError keeps only the code slot and the locked-slot list written before __init__.
        # Both rules reproduce every failed deploy in the sample whose failure stage matches GenVM's.
        post = (state.as_studio() if result[0] == 2 else locals().get("pre_init_state")) or {}
    lr = tx["leader"]
    rec = base64.b64decode(lr.get("result") or "")
    out.update(
        status="ran", ms=int((time.time() - t0) * 1000),
        nondet_used=used["n"], nondet_recorded=len(recorded), messages=used["messages"],
        result_code=result[0], recorded_code=rec[0] if rec else None,
        result_match=(result == rec), code_match=(bool(rec) and result[0] == rec[0]),
        state_hash=state_hash(post),
        state_match=(None if lr.get("contract_state_hash") is None else state_hash(post) == lr.get("contract_state_hash")),
        result_sha=hashlib.sha256(result).hexdigest()[:16],
        local_head=result[:120].hex(), chain_head=rec[:120].hex(),
    )
    if os.environ.get("REPLAY_DUMP_STATE"):
        out["post_state"] = post
    return out


def main():
    payload = json.load(sys.stdin)
    # one job {"source", "txs", ...} or a batch {"jobs": [...]} (amortises interpreter start-up)
    for job in payload.get("jobs", [payload]):
        run_job(job, payload)


def run_job(job, payload):
    d = tempfile.mkdtemp()
    src = os.path.join(d, "contract.py")
    open(src, "w").write(job["source"])
    for tx in job["txs"]:
        if tx["type"] == 1:
            tx["code_b64"] = base64.b64encode(job["source"].encode()).decode()
        try:
            r = replay_one(src, tx, job.get("sdk", payload.get("sdk", "v0.2.16")),
                           job.get("perturb") or payload.get("perturb") or {})
        except BaseException as e:  # SystemExit from contract code etc.
            r = {"hash": tx["hash"], "status": "harness_error", "reason": f"{type(e).__name__}: {e}"[:300]}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
