"""Supplementary S2 (post-hoc, not pre-registered; README "Deviations"). For contracts that a structural
rule flags but that deployed and ran: (a) ask Studionet for the contract schema (gen_getContractSchema),
and (b) call the flagged method itself, which the pre-registered plan did not do.

python -I scripts/lintgt_s2.py   -> data/runtime_supplementary/S2.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lintgt_live as L  # noqa: E402

SCHEMA_CASES = ["CTL-clean", "E013-dunder", "E013-mangled", "E013-probe-undefined-handler", "E017-zero",
                "E018-key-u64", "E018-key-bool", "E018-key-bigint", "E019-receive-undecorated",
                "E019-receive-payable", "E019-receive-write", "E021-varargs", "E021-kwargs",
                "E022-public-no-self", "E022-probe-staticmethod", "E022-probe-classmethod", "E106-set-param",
                "E107-bad-return-ref", "W106-float-param", "W020-view-no-return"]
CALLS = [("E022-public-no-self", "ping", []), ("E013-dunder", "__ping__", []), ("E013-mangled", "__ping", []),
         ("E013-mangled", "_C__ping", []), ("E021-varargs", "run", ["a", "b"]), ("E106-set-param", "run", [[1, 2]]),
         ("W106-float-param", "run", [2.5])]


def main():
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    out_p = os.path.join(L.ROOT, "data", "runtime_supplementary", "S2.json")
    out = json.load(open(out_p)) if os.path.exists(out_p) else {"schema": {}, "calls": {}}
    acct = create_account(L.load_key("glint-gt-1"))
    client = create_client(chain=studionet, account=acct)
    addr = {c: json.load(open(os.path.join(L.ROOT, "data", "runtime", c + ".json"))).get("address")
            for c in set(SCHEMA_CASES) | {x[0] for x in CALLS}}
    for c in SCHEMA_CASES:
        if c in out["schema"]:
            continue
        try:
            out["schema"][c] = {"ok": True, "schema": L.rpc("gen_getContractSchema", [addr[c]])}
        except RuntimeError as e:
            out["schema"][c] = {"ok": False, "error": str(e)[:600]}
        print("schema", c, out["schema"][c]["ok"], flush=True)
    for c, fn, args in CALLS:
        key = f"{c}:{fn}:{json.dumps(args)}"
        if key in out["calls"]:
            continue
        try:
            h = client.write_contract(address=addr[c], function_name=fn, args=args,
                                      fees=client.estimate_transaction_fees())
            out["calls"][key] = L.wait(h if isinstance(h, str) else "0x" + bytes(h).hex())
        except Exception as e:
            out["calls"][key] = {"rpc_error": str(e)[:600]}
        t = out["calls"][key]
        print("call", key, t.get("status"), t.get("exec"), t.get("rpc_error", "")[:100], flush=True)
        with open(out_p, "w") as f:
            json.dump(out, f, indent=1, sort_keys=True, default=str)
            f.write("\n")
    with open(out_p, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
        f.write("\n")


if __name__ == "__main__":
    main()
