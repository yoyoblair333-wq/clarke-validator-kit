"""Throw-away key storage in ~/.config/glkit/keys.json (outside the repository).

Every read-modify-write of keys.json happens under an exclusive flock on keys.json.lock,
as the kit's other runners expect. Values are hex strings; nothing here prints a key.
Roles used by this study:
  qdv-sender      secp256k1 account that sends the studionet transactions
  qdv-v2-lms-<i>  production LMS co-signer i (receipt format v2): hex(I || SEED), 16 + 24 bytes
  qdv-v2-lms-outsider     an LMS key that is NOT in any committee (negative test)
  qdv-v2-reusetest-lms-0  one-key TEST committee on a separate deployment; one of its
                          leaves is burned on purpose by the leaf-reuse negative test
  qdv-lms-0..2, qdv-lms-outsider  retired v1 roles (superseded run); never used again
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
