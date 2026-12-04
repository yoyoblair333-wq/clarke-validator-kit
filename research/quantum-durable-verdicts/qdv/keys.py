"""Throw-away key storage in ~/.config/glkit/keys.json (outside the repository).

Every read-modify-write of keys.json happens under an exclusive flock on keys.json.lock,
as the kit's other runners expect. Values are hex strings; nothing here prints a key.
Roles used by this study:
  qdv-sender      secp256k1 account that sends the studionet transactions
  qdv-lms-<i>     LMS co-signer i: hex(I || SEED), 16 + 24 bytes
  qdv-lms-outsider  an LMS key that is NOT in the committee (negative test)
"""
import fcntl, json, os

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")


def get_or_create(role: str, make) -> str:
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role not in keys:
                keys[role] = make()
                tmp = KEYS + ".qdv.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[role]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
