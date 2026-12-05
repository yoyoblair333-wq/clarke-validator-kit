"""Python adapter: one implementation per process, JSONL in on stdin, JSONL out on stdout.

    python -I cdfuzz/pyworker.py <impl> <work/src dir> [--flavor F]

Requests:  {"id": 7, "op": "e", "ct": "<CT>"}   encode a value
           {"id": 7, "op": "d", "h": "<hex>"}   decode bytes
Replies:   {"id": 7, "ok": 1, "h": "<hex>"} | {"id": 7, "ok": 1, "ct": "<CT>"}
           {"id": 7, "ok": 0, "e": "<ExceptionType>: <message prefix>"}
           {"id": 7, "ok": 2, "e": "timeout"}   (per-request time limit, 5 s)

Each implementation's own calldata files are executed unchanged. Only their imports of unrelated
SDK parts (the GenVM reflect helper, used for error-message decoration) are replaced by a stub;
the Address classes are the implementations' own, loaded from their own files.
Flavors (exploratory E1): bytes leaves passed as 'bytearray' or 'memoryview' instead of bytes.
"""
import importlib.util
import json
import os
import signal
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cdfuzz import ct  # noqa: E402


def _load(name, path, package=None):
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=None)
    mod = importlib.util.module_from_spec(spec)
    if package is not None:
        mod.__package__ = package
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _pkg(name, path=None):
    m = types.ModuleType(name)
    m.__path__ = [path] if path else []
    sys.modules[name] = m
    return m


def _reflect_stub(name):
    import contextlib

    m = types.ModuleType(name)

    @contextlib.contextmanager
    def context_notes(msg):
        try:
            yield
        except BaseException as e:
            e.add_note(msg)
            raise

    m.context_notes = context_notes
    m.repr_type = lambda t: getattr(t, "__qualname__", repr(t))
    sys.modules[name] = m
    return m


def load_impl(impl, src):
    """Return (encode, decode, Address class, address->bytes)."""
    if impl == "genlayer-py@0.19.2":
        from genlayer_py.abi import calldata as cd          # the installed PyPI wheel, as users get it
        from genlayer_py.types import CalldataAddress as A
        return cd.encode, cd.decode, A, lambda x: x.as_bytes if isinstance(x, A) else None
    if impl == "genvm-py-std@v0.3.0-rc7":
        root = os.path.join(src, "genvm-rc7", "runners", "genlayer-py-std", "src", "genlayer")
        _pkg("genlayer", root)
        _pkg("genlayer.types", os.path.join(root, "types"))
        _load("genlayer.types.keccak", os.path.join(root, "types", "keccak.py"), "genlayer.types")
        T = _load("genlayer.types", os.path.join(root, "types", "__init__.py"), "genlayer.types")
        _pkg("genlayer._internal", os.path.join(root, "_internal"))
        _reflect_stub("genlayer._internal.reflect")
        cd = _load("genlayer.calldata", os.path.join(root, "calldata", "__init__.py"), "genlayer.calldata")
        A = T.Address
        return cd.encode, cd.decode, A, lambda x: x.as_bytes if isinstance(x, A) else None
    if impl == "genvm-py-std@v0.2.16":
        root = os.path.join(src, "genvm-v0216", "runners", "genlayer-py-std", "src", "genlayer")
        _pkg("genlayer", root)
        _pkg("genlayer.py", os.path.join(root, "py"))
        _load("genlayer.py.keccak", os.path.join(root, "py", "keccak.py"), "genlayer.py")
        T = _load("genlayer.py.types", os.path.join(root, "py", "types.py"), "genlayer.py")
        _pkg("genlayer.py._internal", os.path.join(root, "py", "_internal"))
        _reflect_stub("genlayer.py._internal.reflect")
        cd = _load("genlayer.py.calldata", os.path.join(root, "py", "calldata.py"), "genlayer.py")
        A = T.Address
        return cd.encode, cd.decode, A, lambda x: x.as_bytes if isinstance(x, A) else None
    if impl == "studio-backend@v0.123.6":
        root = os.path.join(src, "studio", "backend")
        _pkg("backend", root)
        _pkg("backend.node", os.path.join(root, "node"))
        T = _load("backend.node.types", os.path.join(root, "node", "types.py"), "backend.node")
        _pkg("backend.node.genvm", os.path.join(root, "node", "genvm"))
        _pkg("backend.node.genvm.origin", os.path.join(root, "node", "genvm", "origin"))
        cd = _load("backend.node.genvm.origin.calldata", os.path.join(root, "node", "genvm", "origin", "calldata.py"),
                   "backend.node.genvm.origin")
        A = T.Address
        return cd.encode, cd.decode, A, lambda x: x.as_bytes if isinstance(x, A) else None
    if impl.startswith("broken-"):
        from cdfuzz import broken
        return broken.load(impl)
    raise SystemExit("unknown impl " + impl)


class _Timeout(Exception):
    pass


def _alarm(_s, _f):
    raise _Timeout()


def main(argv):
    impl, src = argv[0], argv[1]
    flavor = argv[3] if len(argv) > 3 and argv[2] == "--flavor" else None
    enc, dec, A, addr_bytes = load_impl(impl, src)
    mk_bytes = {None: bytes, "bytearray": bytearray, "memoryview": lambda b: memoryview(bytes(b))}[flavor]
    signal.signal(signal.SIGALRM, _alarm)
    out = sys.stdout
    for line in sys.stdin:
        req = json.loads(line)
        rep = {"id": req["id"]}
        try:
            signal.alarm(5)
            if req["op"] == "e":
                v = ct.loads(req["ct"], mk_addr=A, mk_bytes=mk_bytes)
                rep.update(ok=1, h=bytes(enc(v)).hex())
            else:
                v = dec(bytes.fromhex(req["h"]))
                rep.update(ok=1, ct=ct.dumps(v, addr_bytes=addr_bytes))
        except _Timeout:
            rep.update(ok=2, e="timeout")
        except BaseException as e:  # noqa: BLE001 - every exception is an outcome we record
            if isinstance(e, KeyboardInterrupt):
                raise
            rep.update(ok=0, e="%s: %s" % (type(e).__name__, str(e)[:80]))
        finally:
            signal.alarm(0)
        out.write(json.dumps(rep) + "\n")
    out.flush()


if __name__ == "__main__":
    main(sys.argv[1:])
