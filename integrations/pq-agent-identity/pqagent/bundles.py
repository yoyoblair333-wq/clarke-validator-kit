"""Build the argument lists for every PQAgentRegistry write. Public outputs only (addresses, public
keys, signatures); secrets stay inside the key objects and are never returned or printed."""
import hashlib
import json

from .ns import core

C = core()


def ecdsa(priv_hex: str, payload: bytes) -> str:
    """EIP-191 personal_sign over sha256(payload): what pa_classical_ok checks."""
    from eth_account import Account
    from eth_account.messages import encode_defunct
    sm = Account.sign_message(encode_defunct(primitive=hashlib.sha256(payload).digest()), private_key=priv_hex)
    return bytes(sm.signature).hex()


def payload(ctx: dict, kind: bytes, agent_id: int, classical: str, fields: bytes) -> bytes:
    return C.pa_payload(kind, ctx["chain_id"], ctx["registry"], ctx["agent_registry"], agent_id, classical, fields)


def policy(ctx, agent_id, classical, priv, text):
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    p = payload(ctx, b"POL_", agent_id, classical, C.pa_policy_fields(sha))
    return [agent_id, sha, ecdsa(priv, p)], {"policy_sha256": sha}


def register(ctx, agent_id, classical, priv, seq, key, sign_ctx=None):
    """sign_ctx: sign a payload built for a DIFFERENT context (cross-registry replay demo)."""
    fields = C.pa_bind_fields(C.PA_BIND_REGISTER, seq, C.PA_SCHEME_LMS, key.pk, "")
    p = payload(sign_ctx or ctx, b"BIND", agent_id, classical, fields)
    q, sig = key.sign(p)
    bid = C.pa_digest(payload(ctx, b"BIND", agent_id, classical, fields))
    return ([agent_id, seq, C.PA_SCHEME_LMS, key.pk.hex(), ecdsa(priv, p), sig.hex()],
            {"binding_id": bid, "key_id": C.pa_key_id(C.PA_SCHEME_LMS, key.pk), "leaf": q})


def rotate(ctx, agent_id, classical, priv, seq, old_key, new_key, prev_id, sign_old=True):
    fields = C.pa_bind_fields(C.PA_BIND_ROTATE, seq, C.PA_SCHEME_LMS, new_key.pk, prev_id)
    p = payload(ctx, b"BIND", agent_id, classical, fields)
    osig = old_key.sign(p)[1].hex() if (sign_old and old_key is not None) else ""
    nq, nsig = new_key.sign(p)
    return ([agent_id, seq, C.PA_SCHEME_LMS, new_key.pk.hex(), ecdsa(priv, p) if priv else "", osig, nsig.hex()],
            {"binding_id": C.pa_digest(p), "key_id": C.pa_key_id(C.PA_SCHEME_LMS, new_key.pk), "leaf": nq})


def action(ctx, agent_id, classical, seq, binding_id, body: dict, priv=None, key=None, reuse_leaf=None):
    body_json = C.pa_canon(body)
    fields = C.pa_action_fields(binding_id, seq, body["kind"], body_json.encode("utf-8"))
    p = payload(ctx, b"ACT_", agent_id, classical, fields)
    meta = {"action_digest": C.pa_digest(p)}
    sig = ""
    if key is not None:
        if reuse_leaf is not None:
            sig = key.unsafe_sign_at_for_test(reuse_leaf, p).hex()     # TEST-ONLY: deliberate leaf reuse
            meta["leaf"] = reuse_leaf
        else:
            q, s = key.sign(p)
            sig, meta["leaf"] = s.hex(), q
    return [agent_id, seq, binding_id, body_json, ecdsa(priv, p) if priv else "", sig], meta


def claim(ctx, agent_id, classical, claimant, statement, priv=None, key=None) -> dict:
    p = payload(ctx, b"CLM_", agent_id, classical, C.pa_claim_fields(claimant, statement))
    return {"claimant": claimant, "statement": statement, "ecdsa_sig": ecdsa(priv, p) if priv else "",
            "pq_sig": key.sign(p)[1].hex() if key is not None else ""}


def evidence(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
