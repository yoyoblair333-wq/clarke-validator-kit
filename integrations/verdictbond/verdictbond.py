# ====================== verdictbond v1.0 (MIT) - pure rules, inlined into the contract ======================
# Everything the contract decides in deterministic code: receipt signals -> risk tier -> premium,
# bond states and settlement. No model calls and no I/O here, so the same functions run in GenVM,
# in the tests and in verify-independent tooling. Standard library only.
import json
from datetime import datetime, timezone

VB_VERSION = "1.0"
VB_TIERS = ("CALM", "MURMUR", "CONTESTED", "UNWITNESSED", "UNDETERMINED")
# tier -> (risk_bps, load_bps): the chance, in basis points, that one fresh re-adjudication of the
# question disagrees with the standing verdict, and one posterior standard deviation of that
# estimate. Fitted by calibrate.py on the TRAIN split only (data/calibration.json, "tier_table");
# tests/test_library.py fails if these numbers and that file ever differ.
VB_TABLE = {
    "CALM": (235, 106),
    "MURMUR": (2581, 912),
    "CONTESTED": (2565, 1002),
    "UNWITNESSED": (1415, 711),
    "UNDETERMINED": (6568, 1794),
}
VB_MARGIN_BPS = 100                      # flat underwriting margin on top of risk + load
VB_SIGNALS = {                           # signal -> (lo, hi); every one is read from the verdict's receipt
    "rounds": (1, 16), "rotations": (0, 15), "disagree": (0, 200), "timeouts": (0, 200),
    "families": (0, 12), "leader_only": (0, 1), "undetermined": (0, 1),
}
VB_ALLOWANCE = 1_000_000                 # play-money units every address starts with (no value; testnet demo)
VB_MAX_PAYOUT = 100_000
VB_MIN_WINDOW, VB_MAX_WINDOW = 60, 30 * 86400
VB_MAX_QUESTION = 2400
VB_NO_VERDICT = "<NO_VERDICT>"


class VbError(Exception):
    pass


def vb_epoch(iso) -> int:
    """Transaction datetime (ISO 8601) -> whole seconds since 1970 UTC."""
    s = str(iso).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int((dt - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds())


def vb_signals(obj) -> dict:
    """JSON text or dict -> validated signals (exact key set, integers in range)."""
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except ValueError:
            raise VbError("signals must be a JSON object")
    if not isinstance(obj, dict) or set(obj.keys()) != set(VB_SIGNALS.keys()):
        raise VbError("signals must have exactly the keys " + ", ".join(sorted(VB_SIGNALS)))
    out = {}
    for k, (lo, hi) in VB_SIGNALS.items():
        v = obj[k]
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise VbError("signal %s must be an integer %d..%d" % (k, lo, hi))
        out[k] = v
    if out["rotations"] >= out["rounds"]:
        raise VbError("rotations must be fewer than rounds")
    return out


def vb_tier(sig: dict) -> str:
    """Pre-registered tiering, first match wins:
       UNDETERMINED  no majority stood (result_name is not MAJORITY_AGREE)
       UNWITNESSED   leader-only run: no validator checked the verdict
       CONTESTED     3+ disagree votes, or at least one leader rotation
       MURMUR        1-2 disagree votes
       CALM          no disagreement at all"""
    if sig["undetermined"]:
        return "UNDETERMINED"
    if sig["leader_only"]:
        return "UNWITNESSED"
    if sig["disagree"] >= 3 or sig["rotations"] >= 1:
        return "CONTESTED"
    if sig["disagree"] >= 1:
        return "MURMUR"
    return "CALM"


def vb_quote(payout, sig: dict) -> dict:
    """Premium = ceil(payout x (risk + load + margin) / 10,000), capped at the payout."""
    p = int(payout)
    if not 1 <= p <= VB_MAX_PAYOUT:
        raise VbError("payout must be 1..%d units" % VB_MAX_PAYOUT)
    tier = vb_tier(sig)
    risk, load = VB_TABLE[tier]
    bps = min(10000, risk + load + VB_MARGIN_BPS)
    prem = min(p, -(-p * bps // 10000))
    return {"tier": tier, "risk_bps": risk, "load_bps": load, "margin_bps": VB_MARGIN_BPS,
            "premium_bps": bps, "premium": prem, "payout": p}


def vb_labels(text) -> list:
    """'YES,NO' -> ["YES", "NO"]: 2-6 distinct labels of A-Z, 0-9 and _ (1-16 chars)."""
    labs = [x.strip() for x in str(text).split(",")]
    if not 2 <= len(labs) <= 6 or len(set(labs)) != len(labs):
        raise VbError("labels must be 2-6 distinct, comma-separated")
    for x in labs:
        if not 1 <= len(x) <= 16 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for c in x):
            raise VbError("labels use A-Z, 0-9 and _ only (1-16 characters)")
    return labs


def vb_task(labels) -> str:
    return ("The data is a question with the facts needed to decide it. Decide the question from those "
            "facts alone and answer with exactly one label: %s." % ", ".join(labels))


def vb_verdict_of(rec: dict) -> str:
    """glshield record -> the stored verdict ("<NO_VERDICT>" unless the model answered within schema)."""
    if isinstance(rec, dict) and rec.get("status") == "OK" and isinstance(rec.get("answer"), dict):
        return str(rec["answer"].get("verdict", VB_NO_VERDICT))
    return VB_NO_VERDICT


def vb_settlement(bond: dict, case: dict, now: int) -> dict:
    """Deterministic settlement of one bond once the case's appeal window has closed.
    OFFERED (never underwritten) -> REFUNDED: the buyer gets the premium back.
    ACTIVE and the standing verdict differs from the one insured -> PAID: buyer gets the payout from
      the underwriter's collateral; the underwriter keeps the premium.
    ACTIVE and unchanged -> EXPIRED: the underwriter gets collateral + premium back."""
    if bond["state"] not in ("OFFERED", "ACTIVE"):
        raise VbError("bond already settled")
    if now <= case["deadline"]:
        raise VbError("appeal window still open until %d" % case["deadline"])
    if bond["state"] == "OFFERED":
        return {"state": "REFUNDED", "to_buyer": bond["premium"], "to_underwriter": 0, "overturned": None}
    flipped = case["verdict"] != bond["insured_verdict"]
    if flipped:
        return {"state": "PAID", "to_buyer": bond["payout"], "to_underwriter": bond["premium"], "overturned": True}
    return {"state": "EXPIRED", "to_buyer": 0, "to_underwriter": bond["payout"] + bond["premium"], "overturned": False}

# ====================== verdictbond v1.0 - end ======================
