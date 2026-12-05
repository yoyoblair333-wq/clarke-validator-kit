"""Throw-away key material for the studionet demo, kept in ~/.config/glkit/keys.json (outside the repository).

One role, "pqvrf": a 32-byte master secret (hex). Every live secret is derived from it with HMAC-SHA256:
  sender           secp256k1 account that sends the studionet transactions
  vrf/live/<i>     validator i's VRF secret sk (i = 0..47) for the on-chain run
  vrf/live/outsider  a key whose root is never registered (tamper case "key not in set")
  onion/<i>        validator i's hash-onion seed for the keccak-only baseline. By construction the third onion
                   reveal IS this seed, so it is public after the baseline's epoch 3 (an HMAC output; it says
                   nothing about the master). The leak scan therefore does not treat onion seeds as secret.
Every read-modify-write of keys.json happens under an exclusive flock on keys.json.lock. Nothing here
prints a secret. The offline simulation does NOT use these keys (see sim_sk below: public by design).
"""
import fcntl
import hashlib
import hmac
import json
import os
import secrets

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "pqvrf"
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def _master(create: bool = True) -> bytes:
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                if not create:
                    raise KeyError("role pqvrf missing")
                keys[ROLE] = secrets.token_hex(32)
                tmp = KEYS + ".pqvrf.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return bytes.fromhex(keys[ROLE])
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def derive(label: str, create: bool = True) -> bytes:
    return hmac.new(_master(create), label.encode(), hashlib.sha256).digest()


def live_sk(i) -> bytes:
    return derive("vrf/live/%s" % i)


def onion_seed(i) -> bytes:
    return derive("onion/%d" % i)


def sender_key_hex() -> str:
    k = int.from_bytes(derive("sender"), "big")
    if not 0 < k < SECP_N:
        raise ValueError("derived sender key out of range")
    return "0x" + k.to_bytes(32, "big").hex()


def all_secrets(n_validators: int = 48):
    """For the leak scan only: every live secret, hex lower case. Never printed."""
    try:
        m = _master(create=False)
    except (KeyError, FileNotFoundError):
        return []
    out = [m.hex(), sender_key_hex()[2:]]
    for i in list(range(n_validators)) + ["outsider"]:
        out.append(live_sk(i).hex())
    return out


def sim_sk(i: int) -> bytes:
    """Offline-simulation secret for validator i. PUBLIC BY DESIGN so anyone can regenerate the 480,000
    offline proofs; never used on chain."""
    return hashlib.sha256(b"GLPQVRF/sim/v1/sk\x00" + i.to_bytes(2, "big")).digest()
