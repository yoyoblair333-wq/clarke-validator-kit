"""Build the argument list for PQKeyRegistry.submit: payload, PQ signatures, operator signature.

Used by the CLI and by the live demo. Nothing here prints or returns secret material.
"""
from .payload import ACT_REGISTER, ACT_ROTATE, ACT_REVOKE, encode_payload, payload_digest, key_id


def operator_sign(operator_priv_hex: str, digest: bytes) -> bytes:
    """EIP-191 personal_sign of a 32-byte digest with the operator's classical key."""
    from eth_account import Account
    from eth_account.messages import encode_defunct
    sm = Account.sign_message(encode_defunct(primitive=digest), private_key=operator_priv_hex)
    return bytes(sm.signature)


def make_bundle(action: int, chain_id: int, registry: str, validator: dict, operator_priv_hex: str,
                new_key=None, old_key=None, old_sign: bool = True, floor_new: int = -1, floor_old: int = -1,
                override_pk: bytes = None, override_scheme: int = None) -> dict:
    """validator = {"wallet", "owner", "operator", "seq", "key_id"} as the registry reports it.

    Returns {"args": [...submit args...], "payload_hex", "meta"}. The caller sends args from the
    OWNER account. override_* exist only so the demo can build deliberately wrong bundles."""
    seq = int(validator["seq"]) + 1
    if action == ACT_REVOKE:
        pk, scheme = old_key.pk, old_key.scheme
    else:
        pk, scheme = new_key.pk, new_key.scheme
    if override_pk is not None:
        pk = override_pk
    if override_scheme is not None:
        scheme = override_scheme
    payload = encode_payload(chain_id, registry, action, validator["wallet"], validator["owner"],
                             validator["operator"], seq, scheme, pk, validator.get("key_id") or "")
    digest = payload_digest(payload)
    meta = {"seq": seq, "scheme": scheme, "key_id": key_id(scheme, pk), "payload_sha256": digest.hex()}
    new_sig = b""
    if action in (ACT_REGISTER, ACT_ROTATE):
        q, new_sig = new_key.sign(payload, chain_floor=floor_new)
        meta["new_index"] = q
    old_sig = b""
    if action in (ACT_ROTATE, ACT_REVOKE) and old_sign and old_key is not None:
        q, old_sig = old_key.sign(payload, chain_floor=floor_old)
        meta["old_index"] = q
    op_sig = operator_sign(operator_priv_hex, digest)
    args = [action, validator["wallet"], seq, scheme, pk.hex(), new_sig.hex(), old_sig.hex(), op_sig.hex()]
    return {"args": args, "payload_hex": payload.hex(), "meta": meta}
