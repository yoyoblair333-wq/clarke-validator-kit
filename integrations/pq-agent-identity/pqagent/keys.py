"""TEST-ONLY demo keys. Nothing here is for real use and nothing is ever printed.

One 32-byte master secret is stored under the role "pq-agent-identity-demo" in
~/.config/glkit/keys.json (GLKIT_KEYS), created once and written only under an exclusive flock on
keys.json.lock (file mode 0600). Every demo key is derived from it with
HMAC-SHA256(master, "TEST-ONLY/pqagent/v1/" + label): the classical secp256k1 key of each agent
(and of the forgers, who are GIVEN the victim's classical key: that is the post-Q-day threat model),
the transaction sender key, and the LMS seeds. LMS keys use research/pq-key-registry's PQKey and its
StatefulSigner (reserve-before-sign leaf guard); state lives in ~/.config/glkit/pqagent-state.
"""
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import sys
import pathlib

KIT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KIT / "research" / "pq-key-registry"))
from pqreg.keys import PQKey  # noqa: E402  (sibling; LMS keygen/sign + leaf guard)

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "pq-agent-identity-demo"
LABEL = b"TEST-ONLY/pqagent/v1/"
STATE = os.environ.get("PQAGENT_STATE") or os.path.expanduser("~/.config/glkit/pqagent-state")
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
LMS_TYPES = (6, 3)        # LMS_SHA256_M32_H10 / LMOTS_SHA256_N32_W4: 1,024 leaves, 2,508-byte signatures


def master(create: bool = True) -> bytes:
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                if not create:
                    raise KeyError("no demo master")
                keys[ROLE] = secrets.token_hex(32)
                tmp = KEYS + ".pqagent.tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    json.dump(keys, f)
                os.replace(tmp, KEYS)
                os.chmod(KEYS, 0o600)
            return bytes.fromhex(keys[ROLE])
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def derive(m: bytes, label: str, n: int = 32) -> bytes:
    out, c = b"", 0
    while len(out) < n:
        out += hmac.new(m, LABEL + label.encode() + bytes([c]), hashlib.sha256).digest()
        c += 1
    return out[:n]


def secp(m: bytes, label: str) -> str:
    c = 0
    while True:
        k = int.from_bytes(derive(m, "secp/%s/%d" % (label, c)), "big")
        if 0 < k < SECP_N:
            return "%064x" % k
        c += 1


def address(priv_hex: str) -> str:
    from eth_account import Account
    return Account.from_key(priv_hex).address.lower()


def lms_key(m: bytes, label: str, state_dir: str = None) -> PQKey:
    mat = {"I": derive(m, "lms/%s/I" % label, 16).hex(), "seed": derive(m, "lms/%s/seed" % label).hex(),
           "lmstype": LMS_TYPES[0], "otstype": LMS_TYPES[1]}
    return PQKey("LMS-SHA256", mat, test_only=True, state_dir=state_dir or STATE)


def all_secret_values(m: bytes, labels_secp, labels_lms) -> list:
    """For the leak scan only: every derived secret, as lowercase hex."""
    out = [m.hex()]
    out += [secp(m, l) for l in labels_secp]
    for l in labels_lms:
        out += [derive(m, "lms/%s/seed" % l).hex()]
    return out
