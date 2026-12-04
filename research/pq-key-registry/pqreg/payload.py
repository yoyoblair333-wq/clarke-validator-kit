# ===================== pqreg.payload (MIT) - begin =====================
# The registration payload: one canonical byte string that the new post-quantum key, the old
# post-quantum key (on rotation) and the validator's classical operator key all sign.
# Every field that decides WHAT is being authorised is inside it, so a signature cannot be
# replayed onto another chain, registry, validator, owner, operator, sequence number or key.
import hashlib

PQREG_MAGIC = b"GLPQREG1"
PQREG_CTX = b"GLPQREG1"          # FIPS 204/205 context string for ML-DSA and SLH-DSA
ACT_REGISTER, ACT_ROTATE, ACT_REVOKE = 1, 2, 3
ACTION_NAMES = {ACT_REGISTER: "register", ACT_ROTATE: "rotate", ACT_REVOKE: "revoke"}

# scheme id -> (family, parameter set name). LMS parameters travel inside the LMS public key.
SCHEMES = {
    0x0101: ("LMS", "LMS-SHA256"),
    0x0201: ("ML-DSA", "ML-DSA-44"),
    0x0202: ("ML-DSA", "ML-DSA-65"),
    0x0203: ("ML-DSA", "ML-DSA-87"),
    0x0301: ("SLH-DSA", "SLH-DSA-SHA2-128s"),
    0x0302: ("SLH-DSA", "SLH-DSA-SHA2-128f"),
    0x0303: ("SLH-DSA", "SLH-DSA-SHAKE-128s"),
}
SCHEME_IDS = {v[1]: k for k, v in SCHEMES.items()}


def _pl_addr(a: str) -> bytes:
    h = a[2:] if a.startswith(("0x", "0X")) else a
    b = bytes.fromhex(h)
    if len(b) != 20:
        raise ValueError("payload: address must be 20 bytes")
    return b


def key_id(scheme: int, pk: bytes) -> str:
    return hashlib.sha256(b"GLPQREG1/key" + scheme.to_bytes(2, "big") + pk).hexdigest()


def encode_payload(chain_id: int, registry: str, action: int, wallet: str, owner: str, operator: str,
                   seq: int, scheme: int, pk: bytes, prev_key_id: str) -> bytes:
    prev = bytes.fromhex(prev_key_id) if prev_key_id else bytes(32)
    if len(prev) != 32 or not 0 <= seq < 2 ** 32 or action not in ACTION_NAMES or len(pk) > 65535:
        raise ValueError("payload: field out of range")
    return (PQREG_MAGIC + int(chain_id).to_bytes(8, "big") + _pl_addr(registry) + bytes([action])
            + _pl_addr(wallet) + _pl_addr(owner) + _pl_addr(operator) + int(seq).to_bytes(4, "big")
            + int(scheme).to_bytes(2, "big") + len(pk).to_bytes(2, "big") + pk + prev)


def payload_digest(payload: bytes) -> bytes:
    return hashlib.sha256(payload).digest()
# ===================== pqreg.payload (MIT) - end =====================
