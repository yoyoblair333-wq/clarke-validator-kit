#!/usr/bin/env python3
"""Run ONE case in genlayer-test Direct Mode and print one JSON line.

Invoked by run_direct.py with the interpreter of the arm's virtualenv:

    <venv>/bin/python harness/direct_case.py <case-json> <contract-path> <license-file>

What a test author would write, reproduced literally:
    vm = VMContext(); with vm.activate(): vm.sender = ...; [vm.warp(...)]; [mocks]
    c = deploy_contract(path, vm); result = c.<method>(*args); state = c.dump()
Exceptions are caught and classified; nothing else is changed in genlayer-test.
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import normlib  # noqa: E402


def decode_args(a):
    if isinstance(a, dict) and "$bytes" in a:
        return bytes.fromhex(a["$bytes"])
    if isinstance(a, list):
        return [decode_args(x) for x in a]
    return a


def classify(e):
    name = type(e).__name__
    if name == "UserError":
        msg = getattr(e, "message", None)
        if msg is None:
            msg = getattr(e, "data", None)
        return "user_error", name, msg if isinstance(msg, str) else repr(msg)
    if name == "ContractRollback":
        return "user_error", name, getattr(e, "message", str(e))
    try:
        s = str(e)
    except Exception:  # noqa: BLE001
        s = "<str failed>"
    return "vm_error", name, s[:2000]


def main():
    case = json.loads(sys.argv[1])
    path, lic = sys.argv[2], sys.argv[3]
    from gltest.direct.vm import VMContext
    from gltest.direct.loader import deploy_contract, create_address
    import gltest
    out = {"case": case["id"], "python": sys.version.split()[0],
           "gltest_file": os.path.dirname(gltest.__file__)}
    vm = VMContext()
    d = case.get("direct") or {}
    t0 = time.time()
    with vm.activate():
        sender = create_address("dmf-sender")
        vm.sender = sender
        if d.get("warp"):
            vm.warp(d["warp"])
        if d.get("mock_web") == "LICENSE":
            body = open(lic, "rb").read()
            vm.mock_web(re.escape(case["web_url"]), {"status": 200, "body": body, "method": "GET"})
        for pat, resp in d.get("mock_llm", []):
            vm.mock_llm(pat, resp)
        try:
            c = deploy_contract(path, vm)
            out["deploy"] = "ok"
        except BaseException as e:  # noqa: BLE001
            k, n, m = classify(e)
            out.update(deploy="error", outcome="deploy_error", exc_type=n, message=m)
            print("@@DMF@@" + json.dumps(out, sort_keys=True))
            return
        call = case.get("call")
        if call is None:
            out["outcome"] = "deploy_ok"
        else:
            if call.get("value"):
                vm.deal(sender, 10 ** 20)
                vm.value = call["value"]
            try:
                r = getattr(c, call["method"])(*decode_args(call.get("args", [])))
                out.update(outcome="ok", value=normlib.from_python(r))
            except BaseException as e:  # noqa: BLE001
                k, n, m = classify(e)
                out.update(outcome=k, exc_type=n, message=m)
            finally:
                if call.get("value"):
                    vm.value = 0
        try:
            out["dump"] = c.dump()
        except BaseException as e:  # noqa: BLE001
            out["dump_error"] = f"{type(e).__name__}: {e}"[:500]
    out["elapsed_s"] = round(time.time() - t0, 3)
    print("@@DMF@@" + json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
