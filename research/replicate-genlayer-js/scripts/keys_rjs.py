"""Make sure the throw-away studionet key for role "rjs" exists in ~/.config/glkit/keys.json.

The key is created under an exclusive flock on keys.json.lock, written with mode 0600, and never printed.
Only the derived address is printed (and only if eth_account is installed; otherwise "created"/"exists").
Usage: python3 -I scripts/keys_rjs.py [role]
"""
import fcntl
import json
import os
import secrets
import sys

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def ensure(role: str = "rjs") -> str:
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role in keys:
                return "exists"
            while True:
                k = secrets.token_hex(32)
                if 0 < int(k, 16) < SECP256K1_N:
                    break
            keys[role] = k
            tmp = KEYS + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(keys, f)
            os.replace(tmp, KEYS)
            os.chmod(KEYS, 0o600)
            return "created"
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


if __name__ == "__main__":
    print(f"role {sys.argv[1] if len(sys.argv) > 1 else 'rjs'}: {ensure(*(sys.argv[1:2]))}")
