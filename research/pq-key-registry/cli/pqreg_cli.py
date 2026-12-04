#!/usr/bin/env python3
"""pqreg - validator-side CLI for the GenLayer post-quantum key registry (research prototype).

    pqreg keygen  --scheme ML-DSA-44 --out ~/pq/validator.pqkey        # new key, 0600 file
    pqreg info    --key ~/pq/validator.pqkey                            # public facts only
    pqreg bundle  --action register --key NEW.pqkey --registry 0x... --wallet 0x...
                  --operator-keystore operator.json --out reg.json      # sign; no transaction
    pqreg bundle  --action rotate --key NEW.pqkey --old-key OLD.pqkey ...
    pqreg send    --bundle reg.json --registry 0x... --owner-keystore owner.json
    pqreg status  --registry 0x... [--wallet 0x...]

Roles follow GenLayer's staking model: the OPERATOR key (the node's hot key, geth keystore, password
in GENLAYERNODE_PASSWORD as the docs require) co-signs the payload; the OWNER key (cold; password in
PQREG_OWNER_PASSWORD) sends the transaction. Neither secret, nor any post-quantum secret, is ever
printed. Stateful (LMS) keys keep their leaf-index state in ~/.config/glkit/pqreg-state/ and
start above the highest index the registry has seen (lms_floor), so a restored backup cannot
reuse an index.

Offline use (tests, air-gapped signing): `bundle --offline-validator JSON --chain-id N` skips the RPC.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from pqreg import keys as K  # noqa: E402
from pqreg.bundle import make_bundle  # noqa: E402
from pqreg.payload import ACT_REGISTER, ACT_REVOKE, ACT_ROTATE  # noqa: E402

ACTIONS = {"register": ACT_REGISTER, "rotate": ACT_ROTATE, "revoke": ACT_REVOKE}
LMS_PRESETS = {"M32_H10_W4": (6, 3), "M32_H15_W4": (7, 3), "M32_H20_W8": (8, 4), "M24_H10_W4": (11, 7),
               "M24_H15_W4": (12, 7), "M32_H5_W4": (5, 3)}
STUDIONET = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (pq-key-registry cli)"


def load_key(path: str) -> K.PQKey:
    d = json.load(open(path))
    if d.get("schema") != "pqreg.key.v1":
        raise SystemExit("not a pqreg key file")
    return K.PQKey(d["scheme"], d["material"], test_only=bool(d.get("test_only")))


def cmd_keygen(a):
    if os.path.exists(a.out):
        raise SystemExit("refusing to overwrite " + a.out)
    lt = LMS_PRESETS[a.lms]
    mat = K.new_real_key_material(a.scheme, lt)
    key = K.PQKey(a.scheme, mat, test_only=False)
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"schema": "pqreg.key.v1", "scheme": a.scheme, "material": mat, "test_only": False,
                   "pk": key.pk.hex(), "key_id": key.key_id}, f)
    print(json.dumps(key.describe(), indent=1))


def cmd_info(a):
    print(json.dumps(load_key(a.key).describe(), indent=1))


def _client(rpc, priv=None):
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(priv) if priv else None
    return create_client(chain=studionet, account=acct, endpoint=rpc) if rpc != STUDIONET else \
        create_client(chain=studionet, account=acct)


def _read(rpc, registry, fn, args):
    return _client(rpc).read_contract(address=registry, function_name=fn, args=args)


def _keystore(path, env):
    from eth_account import Account
    pw = os.environ.get(env)
    if pw is None:
        raise SystemExit("set %s to the keystore passphrase" % env)
    return Account.decrypt(json.load(open(path)), pw).hex()


def cmd_bundle(a):
    action = ACTIONS[a.action]
    new = load_key(a.key) if a.key and action != ACT_REVOKE else None
    old = load_key(a.old_key) if a.old_key else None
    if a.offline_validator:
        v = json.loads(a.offline_validator)
        chain_id = a.chain_id
        floor_new = floor_old = -1
    else:
        v = dict(_read(a.rpc, a.registry, "get_validator", [a.wallet]))
        v["wallet"] = a.wallet
        chain_id = a.chain_id
        floor_new = int(_read(a.rpc, a.registry, "lms_floor", [new.key_id])) if new else -1
        floor_old = int(_read(a.rpc, a.registry, "lms_floor", [old.key_id])) if old else -1
    op_priv = _keystore(a.operator_keystore, "GENLAYERNODE_PASSWORD")
    b = make_bundle(action, chain_id, a.registry, v, op_priv, new_key=new, old_key=old,
                    old_sign=not a.no_old_signature, floor_new=floor_new, floor_old=floor_old)
    out = {"schema": "pqreg.bundle.v1", "registry": a.registry, "chain_id": chain_id, **b}
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(b["meta"], indent=1))


def cmd_send(a):
    b = json.load(open(a.bundle))
    owner = _keystore(a.owner_keystore, "PQREG_OWNER_PASSWORD")
    c = _client(a.rpc, owner)
    h = c.write_contract(address=b["registry"], function_name="submit", args=b["args"],
                         fees=c.estimate_transaction_fees())
    print(h if isinstance(h, str) else h.hex())


def cmd_status(a):
    if a.wallet:
        print(json.dumps(_read(a.rpc, a.registry, "get_validator", [a.wallet]), indent=1, default=str))
    else:
        print(json.dumps(_read(a.rpc, a.registry, "status", []), indent=1, default=str))


def main(argv=None):
    p = argparse.ArgumentParser(prog="pqreg", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("keygen")
    g.add_argument("--scheme", required=True, choices=["LMS-SHA256", "ML-DSA-44", "ML-DSA-65", "ML-DSA-87",
                                                       "SLH-DSA-SHA2-128s", "SLH-DSA-SHA2-128f", "SLH-DSA-SHAKE-128s"])
    g.add_argument("--lms", default="M32_H10_W4", choices=sorted(LMS_PRESETS))
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_keygen)
    i = sub.add_parser("info")
    i.add_argument("--key", required=True)
    i.set_defaults(fn=cmd_info)
    b = sub.add_parser("bundle")
    b.add_argument("--action", required=True, choices=sorted(ACTIONS))
    b.add_argument("--key")
    b.add_argument("--old-key")
    b.add_argument("--no-old-signature", action="store_true", help="rotate/revoke without the current PQ key (open phase only)")
    b.add_argument("--registry", required=True)
    b.add_argument("--wallet")
    b.add_argument("--rpc", default=STUDIONET)
    b.add_argument("--chain-id", type=int, default=61999)
    b.add_argument("--operator-keystore", required=True)
    b.add_argument("--offline-validator", help='JSON {"wallet","owner","operator","seq","key_id"}')
    b.add_argument("--out", required=True)
    b.set_defaults(fn=cmd_bundle)
    s = sub.add_parser("send")
    s.add_argument("--bundle", required=True)
    s.add_argument("--owner-keystore", required=True)
    s.add_argument("--rpc", default=STUDIONET)
    s.set_defaults(fn=cmd_send)
    t = sub.add_parser("status")
    t.add_argument("--registry", required=True)
    t.add_argument("--wallet")
    t.add_argument("--rpc", default=STUDIONET)
    t.set_defaults(fn=cmd_status)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
