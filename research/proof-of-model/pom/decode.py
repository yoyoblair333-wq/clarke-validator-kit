"""Decoding helpers for Studio receipts."""
import base64


def decode_result(b64):
    """A seat's `result` field -> the returned value as text, or None.

    The field is base64 of one status byte (0 = returned normally) followed by
    GenVM calldata. Strings come back as they are; other values as their repr."""
    if not b64 or not isinstance(b64, str):
        return None
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return None
    if not raw or raw[0] != 0:
        return None
    try:
        from genlayer_py.abi import calldata
        v = calldata.decode(raw[1:])
    except Exception:
        return None
    if v is None:
        return None
    return v if isinstance(v, str) else repr(v)


def seat_tokens(rec):
    """(input tokens, output tokens, billed label) summed over a seat's LLM calls.

    Studio keys token counts by "node-<address>/<model label>"; the label part is the
    provider label that was billed. Returns (None, None, None) for a seat with no LLM call."""
    llm = ((rec.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    if not llm:
        return None, None, None
    tin = sum(int(v.get("input") or 0) for v in llm.values())
    tout = sum(int(v.get("output") or 0) for v in llm.values())
    labels = sorted({k.split("/", 1)[1] if "/" in k else k for k in llm})
    return tin, tout, "|".join(labels)
