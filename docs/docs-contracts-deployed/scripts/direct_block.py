#!/usr/bin/env python3
"""Run ONE block in genlayer-test Direct Mode (child process, invoked by run_direct.py).

    <venv>/bin/python scripts/direct_block.py <case-json> <contract-path>

Deploy with the pre-registered constructor arguments, then run every step in order with the
pre-registered mocks; print one JSON line prefixed @@DCD@@. Nothing in genlayer-test is changed.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

DEAD = "0x000000000000000000000000000000000000dEaD"


def main():
    case = json.loads(sys.argv[1])
    path = sys.argv[2]
    from gltest.direct.vm import VMContext
    from gltest.direct.loader import deploy_contract, create_address
    vm = VMContext()
    out = {"id": case["id"], "steps": []}
    with vm.activate():
        sender = create_address("docs-sender")
        vm.sender = sender
        if isinstance(sender, (bytes, bytearray)):  # create_address() returns 20 raw bytes (amendment 1)
            from eth_utils import to_checksum_address
            shex = to_checksum_address("0x" + bytes(sender).hex())
        else:
            shex = sender.as_hex if hasattr(sender, "as_hex") else str(sender)
        out["sender"] = shex

        def sub(a):
            if a == "$SENDER":
                return shex
            if a in ("$DEAD", "$HELPER"):
                return DEAD
            if isinstance(a, dict) and "$bytes_of" in a:
                return common.block_text(a["$bytes_of"]).encode("utf-8")
            if isinstance(a, dict) and "$int" in a:
                return eval(a["$int"], {})  # pre-registered literal such as "2**256"
            if isinstance(a, dict) and "$hex" in a:
                return bytes.fromhex(a["$hex"])
            if isinstance(a, list):
                return [sub(x) for x in a]
            return a

        for pat, body in case.get("direct_web", []):
            vm.mock_web(pat, {"status": 200, "body": body.encode("utf-8") if isinstance(body, str) else body, "method": "GET"})
        for pat, resp in case.get("direct_llm", []):
            vm.mock_llm(pat, resp)
        try:
            c = deploy_contract(path, vm, *sub(case.get("ctor", [])))
            out["deploy"] = {"ok": True}
        except BaseException as e:  # noqa: BLE001
            out["deploy"] = {"ok": False, "exc": type(e).__name__, "msg": str(e)[:800]}
            print("@@DCD@@" + json.dumps(out, sort_keys=True, default=repr))
            return
        for st in case.get("steps", []):
            rec = {"op": st["op"], "method": st["method"]}
            try:
                if st.get("value"):
                    vm.deal(sender, 10 ** 20)
                    vm.value = st["value"]
                r = getattr(c, st["method"])(*sub(st.get("args", [])))
                rec.update(ok=True, value=common.norm(r))
            except BaseException as e:  # noqa: BLE001
                rec.update(ok=False, exc=type(e).__name__, msg=str(e)[:800])
            finally:
                if st.get("value"):
                    vm.value = 0
            rec["pass"] = common.judge(st["expect"], rec, shex)
            out["steps"].append(rec)
    print("@@DCD@@" + json.dumps(out, sort_keys=True, default=repr))


if __name__ == "__main__":
    main()
