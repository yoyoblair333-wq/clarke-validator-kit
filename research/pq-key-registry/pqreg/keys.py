"""Key material for the validator-side CLI.

Two sources:

* TEST-ONLY demo identities. One 32-byte master secret is stored under the role "pqreg-demo" in
  ~/.config/glkit/keys.json (written only under an exclusive flock on keys.json.lock, mode 0600,
  never printed). Every demo key - classical owner/operator/admin keys, synthetic validator
  wallet addresses and the post-quantum seeds - is derived from it with
  HMAC-SHA256(master, "TEST-ONLY/pqreg/v1/" + label). Every derived PQ key carries
  test_only=True, and the CLI refuses to use one against anything but studionet.
* Real keys (`pqreg keygen --out FILE`): fresh os.urandom seeds, written to a 0600 file that the
  operator keeps offline. Never derived from the demo master.

Secret values are never printed or logged; only public keys, key ids and addresses are.
"""
import fcntl
import hashlib
import hmac
import json
import os
import secrets

from . import lms
from .payload import SCHEME_IDS, key_id
from .secp import SECP_N

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "pqreg-demo"
TEST_LABEL = b"TEST-ONLY/pqreg/v1/"
STATE_DIR = os.environ.get("PQREG_STATE") or os.path.expanduser("~/.config/glkit/pqreg-state")


def demo_master() -> bytes:
    """Create (once) and return the demo master secret. Never printed."""
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                keys[ROLE] = secrets.token_hex(32)
                tmp = KEYS + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    json.dump(keys, f)
                os.replace(tmp, KEYS)
                os.chmod(KEYS, 0o600)
            return bytes.fromhex(keys[ROLE])
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def derive(master: bytes, label: str, n: int = 32) -> bytes:
    out = b""
    c = 0
    while len(out) < n:
        out += hmac.new(master, TEST_LABEL + label.encode() + bytes([c]), hashlib.sha256).digest()
        c += 1
    return out[:n]


def derive_secp(master: bytes, label: str) -> str:
    """Hex private key for a classical demo account. Returned to the caller, never printed."""
    c = 0
    while True:
        k = int.from_bytes(derive(master, "%s/%d" % (label, c)), "big")
        if 0 < k < SECP_N:
            return "%064x" % k
        c += 1


def derive_address(master: bytes, label: str) -> str:
    """A synthetic 20-byte address (stands in for a ValidatorWallet contract on studionet)."""
    return "0x" + derive(master, "wallet/" + label, 20).hex()


class PQKey:
    """A post-quantum signing key. `material` is secret and stays inside this object."""

    def __init__(self, scheme: str, material: dict, test_only: bool, state_dir: str = STATE_DIR,
                 lms_types=(6, 3)):
        self.scheme_name = scheme
        self.scheme = SCHEME_IDS[scheme]
        self.test_only = bool(test_only)
        self._m = material
        self._tree = None
        if scheme == "LMS-SHA256":
            self.lmstype, self.otstype = material.get("lmstype", lms_types[0]), material.get("otstype", lms_types[1])
            m = lms.LMS_TYPES[self.lmstype][0]
            self._ident = bytes.fromhex(material["I"])
            self._seed = bytes.fromhex(material["seed"])[:m]
            self._tree = lms.lms_tree(self.lmstype, self.otstype, self._ident, self._seed)
            self.pk = lms.lms_keygen(self.lmstype, self.otstype, self._ident, self._seed, self._tree)
        elif scheme.startswith("ML-DSA"):
            from dilithium_py.ml_dsa import ML_DSA_44, ML_DSA_65, ML_DSA_87
            impl = {"ML-DSA-44": ML_DSA_44, "ML-DSA-65": ML_DSA_65, "ML-DSA-87": ML_DSA_87}[scheme]
            self._impl = impl
            self.pk, self._sk = impl.key_derive(bytes.fromhex(material["xi"]))
        elif scheme.startswith("SLH-DSA"):
            import slhdsa
            from slhdsa.lowlevel.addresses import Address
            from slhdsa.lowlevel.xmss import XMSS
            par = {"SLH-DSA-SHA2-128s": slhdsa.sha2_128s, "SLH-DSA-SHA2-128f": slhdsa.sha2_128f,
                   "SLH-DSA-SHAKE-128s": slhdsa.shake_128s}[scheme]
            n = par.n
            sk_seed, sk_prf, pk_seed = (bytes.fromhex(material[k])[:n] for k in ("sk_seed", "sk_prf", "pk_seed"))
            root = XMSS(par).node(sk_seed, 0, par.h_m, pk_seed, Address(par.d - 1, 0))
            self._slh = slhdsa.SecretKey((sk_seed, sk_prf, pk_seed, root), par)
            self.pk = pk_seed + root
        else:
            raise ValueError("unknown scheme")
        self.key_id = key_id(self.scheme, self.pk)
        self.stateful = scheme == "LMS-SHA256"
        if self.stateful:
            from .state import StatefulSigner
            h = lms.LMS_TYPES[self.lmstype][1]
            self.signer = StatefulSigner(os.path.join(state_dir, self.key_id + ".json"), self.key_id, h,
                                         self._lms_sign_at)

    def _lms_c(self, q: int, msg: bytes) -> bytes:
        # Deterministic randomiser: a re-sign of the same (q, msg) gives the SAME signature, so an
        # interrupted send can be retried without creating a second one-time signature at q.
        n = lms.LMOTS_TYPES[self.otstype][0]
        return hashlib.sha256(b"pqreg-lms-C" + self._seed + q.to_bytes(4, "big")
                              + hashlib.sha256(msg).digest()).digest()[:n]

    def _lms_sign_at(self, q: int, msg: bytes) -> bytes:
        return lms.lms_sign_at(self.lmstype, self.otstype, self._ident, self._seed, q, msg,
                               self._lms_c(q, msg), self._tree)

    def sign(self, msg: bytes, chain_floor: int = -1):
        """Returns (index or None, signature). Stateful keys go through the index guard."""
        from .payload import PQREG_CTX
        if self.stateful:
            return self.signer.sign(msg, chain_floor)
        if self.scheme_name.startswith("ML-DSA"):
            return None, self._impl.sign(self._sk, msg, ctx=PQREG_CTX)
        return None, self._slh.sign_pure(msg, randomize=True, ctx=PQREG_CTX)

    def unsafe_sign_at_for_test(self, q: int, msg: bytes) -> bytes:
        """TEST-ONLY. Bypasses the index guard to manufacture index-reuse evidence for the demo
        and the tests. Refuses on any key not marked test_only."""
        if not self.test_only:
            raise PermissionError("refusing to bypass the index guard on a non-test key")
        return self._lms_sign_at(q, msg)

    def describe(self) -> dict:
        d = {"scheme": self.scheme_name, "scheme_id": self.scheme, "key_id": self.key_id,
             "pk_bytes": len(self.pk), "test_only": self.test_only}
        if self.stateful:
            d["lms"] = lms.LMS_NAMES[self.lmstype] + "/" + lms.LMOTS_NAMES[self.otstype]
            d["remaining_signatures"] = self.signer.remaining()
        return d


def demo_pq_key(master: bytes, label: str, scheme: str, lms_types=(6, 3), state_dir: str = STATE_DIR) -> PQKey:
    """TEST-ONLY key derived from the demo master."""
    base = "pq/%s/%s" % (scheme, label)
    if scheme == "LMS-SHA256":
        mat = {"I": derive(master, base + "/I", 16).hex(), "seed": derive(master, base + "/seed").hex(),
               "lmstype": lms_types[0], "otstype": lms_types[1]}
    elif scheme.startswith("ML-DSA"):
        mat = {"xi": derive(master, base + "/xi").hex()}
    else:
        mat = {k: derive(master, base + "/" + k).hex() for k in ("sk_seed", "sk_prf", "pk_seed")}
    return PQKey(scheme, mat, test_only=True, state_dir=state_dir)


def new_real_key_material(scheme: str, lms_types=(6, 3)) -> dict:
    if scheme == "LMS-SHA256":
        return {"I": secrets.token_hex(16), "seed": secrets.token_hex(32), "lmstype": lms_types[0],
                "otstype": lms_types[1]}
    if scheme.startswith("ML-DSA"):
        return {"xi": secrets.token_hex(32)}
    return {k: secrets.token_hex(32) for k in ("sk_seed", "sk_prf", "pk_seed")}
