"""NC3: send each reproducer and its fixed twin to Studionet and record both leader receipts. Resumable.

Needs genlayer-py 0.19.2 and eth-account (venv). Test key role "wlf-repro" in GLKIT_KEYS
(default ~/.config/glkit/keys.json), created there if missing; keys are never printed or written elsewhere.
Receipts are read back through the paced, logged reader in scripts/net.py.

venv/bin/python -I scripts/repro.py   -> data/repro_run.json
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "scripts"))
sys.path.insert(0, os.path.join(HERE, "classify"))
import net  # noqa: E402
import primary  # noqa: E402
from sample import reduce_tx  # noqa: E402

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
OUT = os.path.join(HERE, "data", "repro_run.json")
MAX_TX = 25
DECIDED = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")

# (class, pre-registered?, repro spec, fixed spec); spec = ("call", method, args) or ("deploy", file)
CASES = [
    ("DELIBERATE_REVERT", True, ("call", "deposit", [0]), ("call", "deposit", [5])),
    ("UNCAUGHT_EXCEPTION", False, ("call", "balance_of_bad", ["bob"]), ("call", "balance_of_fixed", ["bob"])),
    ("INVALID_PACKAGE", False, ("deploy", "contracts/package_no_header.py"), ("deploy", "contracts/package_fixed.py")),
    ("NONDET_RULE", False, ("call", "ask_bad", []), ("call", "ask_fixed", [])),
    ("MODEL_OUTPUT_PARSE", False, ("call", "parse_bad", []), ("call", "parse_fixed", [])),
    ("RETURN_NOT_ENCODABLE", False, ("call", "ratio_bad", []), ("call", "ratio_fixed", [])),
    ("CALL_ARGS_MISMATCH", False, ("call", "deposit", [1, 2]), ("call", "deposit", [1])),
]


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def load_key(role):
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        json.dump(keys, open(tmp, "w"))
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def wait_record(h, limit=900):
    t0 = time.time()
    while time.time() - t0 < limit:
        time.sleep(12)
        try:
            doc, _ = net.explorer("/transactions/" + h, "repro_poll")
        except RuntimeError:
            continue
        t = doc.get("transaction") or {}
        lr = ((t.get("consensus_data") or {}).get("leader_receipt"))
        if t.get("status") in DECIDED and lr:
            return reduce_tx(t)
    return None


def main():
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet

    run = json.load(open(OUT)) if os.path.exists(OUT) else {"network": "studionet", "cases": [], "sent": {}}

    def save():
        with open(OUT, "w") as f:
            json.dump(run, f, indent=1, sort_keys=True)
            f.write("\n")

    acct = create_account(load_key("wlf-repro"))
    client = create_client(chain=studionet, account=acct)
    run["sender"] = acct.address
    if "funded" not in run:
        try:
            client.fund_account(acct.address, 10 ** 21)
            run["funded"] = True
        except Exception as e:  # noqa: BLE001
            run["funded"] = "error: " + str(e)[:120]
        save()
    fees = client.estimate_transaction_fees()  # one estimate, reused for every transaction

    def send(key, fn):
        if key in run["sent"] and run["sent"][key].get("record"):
            return run["sent"][key]
        if key not in run["sent"]:
            if len(run["sent"]) >= MAX_TX:
                raise RuntimeError("transaction budget reached")
            h = None
            for i in range(4):
                try:
                    h = fn()
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"  retry {key}: {str(e)[:160]}", flush=True)
                    time.sleep(20 * (i + 1))
            if h is None:
                raise RuntimeError(key)
            h = h if isinstance(h, str) else "0x" + bytes(h).hex()
            run["sent"][key] = {"tx": h, "sent_at": now()}
            save()
        rec = wait_record(run["sent"][key]["tx"])
        run["sent"][key]["record"] = rec
        run["sent"][key]["done_at"] = now()
        save()
        f = primary.classify(rec)[0] if rec else None
        print(f"{key}: {run['sent'][key]['tx']} -> {f}", flush=True)
        return run["sent"][key]

    src = open(os.path.join(HERE, "contracts", "reproducers.py")).read()
    dep = send("deploy:reproducers", lambda: client.deploy_contract(code=src, args=[], fees=fees))
    addr = dep["record"]["to"]
    run["reproducers_address"] = addr
    save()

    def spec_fn(spec):
        if spec[0] == "deploy":
            code = open(os.path.join(HERE, spec[1])).read()
            return lambda: client.deploy_contract(code=code, args=[], fees=fees)
        return lambda: client.write_contract(address=addr, function_name=spec[1], args=spec[2], value=0, fees=fees)

    cases = []
    for cls, prereg, rep, fix in CASES:
        r = send(f"{cls}:repro", spec_fn(rep))
        x = send(f"{cls}:fixed", spec_fn(fix))
        cases.append({"class": cls, "pre_registered": prereg, "repro_spec": list(rep), "fixed_spec": list(fix),
                      "repro": {"tx": r["tx"], "record": r["record"]}, "fixed": {"tx": x["tx"], "record": x["record"]}})
    run["cases"] = cases
    run["transactions_sent"] = len(run["sent"])
    save()


if __name__ == "__main__":
    main()
