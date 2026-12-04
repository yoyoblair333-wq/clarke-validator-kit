"""Leaf-index guard for stateful hash-based keys (LMS here; the same rules apply to XMSS).

Reusing a leaf index q for two different messages is catastrophic: the two one-time signatures
together reveal hash-chain values that let anyone forge further messages at that leaf. NIST
SP 800-208 section 8 makes state management the signer's job. This guard follows four rules:

1. Reserve before sign. The next index is written to disk, flushed and fsync'd, under an
   exclusive lock, BEFORE any signature with it exists. A crash after the reservation burns an
   index (safe); it can never hand the same index out twice.
2. Never go backwards. The state file only ever grows; a reservation below the high-water mark
   is refused.
3. Do not trust a restored file. Callers pass the highest index the REGISTRY has already seen
   (chain_floor); the guard starts above max(file, chain). This defeats restore-from-backup and
   a second machine with a copy of the key, the two classic ways XMSS/LMS state gets reused.
4. Remember what was signed. Each reservation records the SHA-256 of the message, so the same
   index is never used for a second, different message even through the raw API wrapper here.

Nothing in this file touches secret key material; the state file holds only indices and digests.
"""
import fcntl
import hashlib
import json
import os
import time


class IndexReuseError(RuntimeError):
    pass


class KeyExhaustedError(RuntimeError):
    pass


class StatefulSigner:
    def __init__(self, state_path: str, key_id: str, height: int, sign_at):
        """sign_at(q, msg) -> signature; the raw, stateless primitive for this key."""
        self.path = state_path
        self.key_id = key_id
        self.capacity = 1 << height
        self._sign_at = sign_at
        os.makedirs(os.path.dirname(os.path.abspath(state_path)), exist_ok=True)

    # -- persistence --------------------------------------------------------------------------
    def _load(self) -> dict:
        if not os.path.exists(self.path):
            return {"schema": "pqreg.lms-state.v1", "key_id": self.key_id, "next": 0,
                    "capacity": self.capacity, "used": {}}
        st = json.load(open(self.path, encoding="utf-8"))
        if st.get("key_id") != self.key_id:
            raise IndexReuseError("state file belongs to another key")
        return st

    def _store(self, st: dict):
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        dfd = os.open(os.path.dirname(os.path.abspath(self.path)), os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

    # -- the guard ----------------------------------------------------------------------------
    def reserve(self, msg: bytes, chain_floor: int = -1) -> int:
        """Atomically claim the next unused index for msg. chain_floor = highest index the
        registry has recorded for this key (-1 if none)."""
        digest = hashlib.sha256(msg).hexdigest()
        with open(self.path + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                st = self._load()
                used_max = max([int(k) for k in st["used"]] + [-1])
                q = max(int(st["next"]), used_max + 1, int(chain_floor) + 1)
                if q >= self.capacity:
                    raise KeyExhaustedError("all %d leaves used" % self.capacity)
                st["used"][str(q)] = {"msg_sha256": digest, "at": time.time()}
                st["next"] = q + 1
                self._store(st)
                return q
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)

    def sign(self, msg: bytes, chain_floor: int = -1):
        q = self.reserve(msg, chain_floor)
        return q, self._sign_at(q, msg)

    def sign_at_reserved(self, q: int, msg: bytes):
        """Re-sign at an index already reserved for exactly this message (e.g. a send that was
        interrupted). Refuses any other message at that index."""
        st = self._load()
        rec = st["used"].get(str(q))
        if rec is None:
            raise IndexReuseError("index %d was never reserved" % q)
        if rec["msg_sha256"] != hashlib.sha256(msg).hexdigest():
            raise IndexReuseError("index %d is already bound to a different message" % q)
        return self._sign_at(q, msg)

    def remaining(self) -> int:
        st = self._load()
        return self.capacity - int(st["next"])
