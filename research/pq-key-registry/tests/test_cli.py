"""The validator-side CLI, offline: keygen -> info -> bundle (operator keystore) -> contract accepts it."""
import json
import os
import subprocess
import sys

import gl_shim

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(HERE, "cli", "pqreg_cli.py")
CONTRACT = os.path.join(HERE, "contracts", "pq_key_registry.py")
REG = "0x" + "cc" * 20


def run(args, env):
    return subprocess.run([sys.executable, CLI] + args, env=env, capture_output=True, text=True, check=True).stdout


def test_cli_keygen_bundle_register_rotate(tmp_path):
    from eth_account import Account
    env = dict(os.environ, PQREG_STATE=str(tmp_path / "state"), GENLAYERNODE_PASSWORD="test-only-passphrase")
    op = Account.create()
    owner = Account.create()
    ks = tmp_path / "operator.json"
    ks.write_text(json.dumps(Account.encrypt(op.key, "test-only-passphrase")))
    k1, k2 = str(tmp_path / "a.pqkey"), str(tmp_path / "b.pqkey")
    out1 = run(["keygen", "--scheme", "LMS-SHA256", "--lms", "M32_H5_W4", "--out", k1], env)
    run(["keygen", "--scheme", "ML-DSA-44", "--out", k2], env)
    assert oct(os.stat(k1).st_mode & 0o777) == "0o600"
    secret = json.load(open(k1))["material"]["seed"]
    assert secret not in out1 and json.loads(out1)["test_only"] is False
    info = json.loads(run(["info", "--key", k1], env))
    assert info["lms"] == "LMS_SHA256_M32_H5/LMOTS_SHA256_N32_W4" and info["remaining_signatures"] == 32

    wallet = "0x" + "ab" * 20
    h = gl_shim.Harness(gl_shim.load_contract(CONTRACT), "0x" + "01" * 20,
                        json.dumps([{"wallet": wallet, "owner": owner.address, "operator": op.address}]), registry=REG)
    v = {"wallet": wallet, "owner": owner.address.lower(), "operator": op.address.lower(), "seq": 0, "key_id": ""}
    b1 = str(tmp_path / "reg.json")
    run(["bundle", "--action", "register", "--key", k1, "--registry", REG, "--operator-keystore", str(ks),
         "--offline-validator", json.dumps(v), "--out", b1], env)
    bundle = json.load(open(b1))
    assert op.key.hex()[2:] not in open(b1).read()
    assert h.call(owner.address.lower(), "submit", *bundle["args"])["action"] == "register"

    v = dict(h.view("get_validator", wallet), wallet=wallet)
    b2 = str(tmp_path / "rot.json")
    meta = json.loads(run(["bundle", "--action", "rotate", "--key", k2, "--old-key", k1, "--registry", REG,
                           "--operator-keystore", str(ks), "--offline-validator", json.dumps(v), "--out", b2], env))
    assert meta["old_index"] == 1                         # leaf 0 went to the proof of possession
    out = h.call(owner.address.lower(), "submit", *json.load(open(b2))["args"])
    assert out["action"] == "rotate" and out["old_key_signed"] is True


def test_cli_refuses_overwrite(tmp_path):
    env = dict(os.environ, PQREG_STATE=str(tmp_path / "state"))
    k = str(tmp_path / "k.pqkey")
    run(["keygen", "--scheme", "ML-DSA-44", "--out", k], env)
    r = subprocess.run([sys.executable, CLI, "keygen", "--scheme", "ML-DSA-44", "--out", k], env=env,
                       capture_output=True, text=True)
    assert r.returncode != 0 and "refusing to overwrite" in r.stderr
