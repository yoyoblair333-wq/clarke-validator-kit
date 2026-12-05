"""Shared, standard-library-only helpers: fragment wrapper, value normal form, step judge, outcome rule.

verify.py re-implements judge() and outcome() independently; keep the two in step with PREREG.md.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_cases():
    return json.load(open(os.path.join(ROOT, "prereg/cases.json")))


def block_text(bid):
    return open(os.path.join(ROOT, "blocks", bid + ".py"), encoding="utf-8").read()


def wrap(text, prefix):
    """Frozen fragment wrapper: the prefix (header + imports) followed by the block, verbatim."""
    return prefix + "\n" + text


def norm(v):
    """JSON normal form for values from Direct Mode (Python objects) and genlayer-py (decoded calldata)."""
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, int):
        return int(v)
    if isinstance(v, float):
        return {"$float": repr(v)}
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"$hex": bytes(v).hex()}
    n = type(v).__name__
    if n == "Address" or hasattr(v, "as_hex"):
        try:
            return v.as_hex
        except Exception:  # noqa: BLE001
            pass
    if isinstance(v, dict) or hasattr(v, "items"):
        try:
            return {str(norm(k)) if not isinstance(norm(k), str) else norm(k): norm(x) for k, x in v.items()}
        except Exception:  # noqa: BLE001
            pass
    if hasattr(v, "__dataclass_fields__"):
        return {k: norm(getattr(v, k)) for k in v.__dataclass_fields__}
    if isinstance(v, (list, tuple, set)) or hasattr(v, "__iter__"):
        try:
            return [norm(x) for x in v]
        except Exception:  # noqa: BLE001
            pass
    return {"$repr": repr(v)[:200]}


def _is_addr(s):
    return isinstance(s, str) and len(s) == 42 and s[:2] == "0x" and all(c in "0123456789abcdefABCDEF" for c in s[2:])


def judge(expect, obs, sender=None):
    """obs = {"ok": bool, "value": normalised value or None}. Returns True/False."""
    ok, v = obs.get("ok"), obs.get("value")
    if "error" in expect:
        return not ok
    if not ok:
        return False
    if "success" in expect:
        return True
    if "eq" in expect:
        return v == expect["eq"]
    if "contains" in expect:
        return isinstance(v, str) and expect["contains"] in v
    if "nonempty_str" in expect:
        return isinstance(v, str) and v.strip() != ""
    if "in" in expect:
        return v in expect["in"]
    if "is_none" in expect:
        return v is None
    if "len" in expect:
        if isinstance(v, dict) and set(v) == {"$hex"}:  # bytes: count bytes, not dict keys (amendment 1)
            return len(v["$hex"]) // 2 == expect["len"]
        return isinstance(v, (list, dict, str)) and len(v) == expect["len"]
    if "dict_eq_sender" in expect:
        return v == {sender: expect["dict_eq_sender"]}
    if "field_eq" in expect:
        k, x = expect["field_eq"]
        return isinstance(v, dict) and v.get(k) == x
    if "addr_list_len" in expect:
        return isinstance(v, list) and len(v) == expect["addr_list_len"] and all(_is_addr(a) for a in v)
    raise ValueError("unknown predicate %r" % expect)


# Studionet outcome rule (PREREG.md section 5). Deploy and write records carry the transaction's
# status name and execution result; read records carry ok/value.
ACCEPTED = ("ACCEPTED", "FINALIZED")


def tx_ok(rec):
    return rec.get("status") in ACCEPTED and rec.get("exec") == "FINISHED_WITH_RETURN"


def tx_class(rec):
    if rec.get("send_error"):
        return "REJECTED"
    if rec.get("status") in ACCEPTED:
        return "OK" if rec.get("exec") == "FINISHED_WITH_RETURN" else "ERROR"
    return "NO_CONSENSUS"


def outcome(deploy, steps):
    """deploy: deploy record; steps: list of (step_spec, record). First failing step decides."""
    if deploy is None:
        return "NOT_RUN"
    c = tx_class(deploy)
    if c != "OK":
        return "DEPLOY_FAIL" if c in ("ERROR", "REJECTED") else "DEPLOY_NO_CONSENSUS"
    for spec, rec in steps:
        if rec is None:
            return "NOT_RUN"
        if spec["op"] == "write":
            c = tx_class(rec)
            want_err = "error" in spec["expect"]
            if c == "NO_CONSENSUS":
                return "NO_CONSENSUS"
            if (c == "OK") == want_err:
                return "CALL_FAIL" if not want_err else "MISMATCH"
        else:
            if not judge(spec["expect"], rec, rec.get("sender")):
                return "READ_FAIL" if (not rec.get("ok") and "error" not in spec["expect"]) else "MISMATCH"
    return "WORKS"
