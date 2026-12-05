"""Raw studionet records -> seat rows, leader records and fees (producer side; verify.py has its own parser).

No network access. The leader's returned record is decoded from the round's eq_outputs with a
small GenLayer calldata string decoder (ULEB128 header: low 3 bits = type, 4 = string; the rest =
byte length). Fee parsing follows research/token-amplification (charged = primary_fee_spent +
message_fee_consumed).
"""
import base64
import gzip
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
RUN = os.path.join(ROOT, "data", "live", "run.json")
TAG = "AA-OUT "


def records():
    seen = {}
    with gzip.open(RAW, "rt", encoding="utf-8") as f:
        for line in f:
            tx = json.loads(line)
            seen[tx["hash"].lower()] = tx
    return seen


def run_log():
    return json.load(open(RUN, encoding="utf-8"))


def _uleb(b, i):
    v, s = 0, 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7F) << s
        s += 7
        if not c & 0x80:
            return v, i


def decode_str(b: bytes):
    v, i = _uleb(b, 0)
    if v & 7 != 4:
        return None
    n = v >> 3
    return b[i:i + n].decode("utf-8")


def norm_model(m):
    m = str(m or "")
    m = m.split("/")[-1] if "/" in m else m
    return m.replace("policy:prd-", "").replace("policy:", "") or None


def bill(r):
    toks = (((r.get("execution_stats") or {}).get("llm") or {}).get("tokens")) or {}
    tin = tout = 0
    model = None
    for k, v in toks.items():
        tin += int(v.get("input") or 0)
        tout += int(v.get("output") or 0)
        model = norm_model(k.split("/", 1)[1] if "/" in k else k)
    return model, tin, tout


def parse_out(r):
    g = r.get("genvm_result") or {}
    so = g.get("stdout") if isinstance(g, dict) else None
    for line in (so or "").splitlines():
        if line.startswith(TAG):
            try:
                return json.loads(line[len(TAG):])
            except ValueError:
                return None
    return None


def rounds(tx):
    return (tx.get("consensus_history") or {}).get("consensus_results") or []


def seats(tx, ri):
    """All seats of round ri: (kind, row)."""
    e = rounds(tx)[ri]
    out = []
    for r in e.get("leader_result") or []:
        out.append(("leader" if r.get("mode") == "leader" else "leader_recheck", r))
    for r in e.get("validator_results") or []:
        out.append(("validator", r))
    rows = []
    for k, (kind, r) in enumerate(out):
        model, tin, tout = bill(r)
        o = parse_out(r)
        nc = r.get("node_config") or {}
        rows.append({"round": ri, "seat": k, "kind": kind, "vote": r.get("vote"),
                     "execution_result": r.get("execution_result"), "processing_ms": r.get("processing_time"),
                     "model": model or norm_model(nc.get("model") or (nc.get("primary_model") or {}).get("model")),
                     "billed": model is not None, "tokens_in": tin, "tokens_out": tout,
                     "has_output": o is not None, "record_ok": (o or {}).get("record_ok", True if o else None),
                     "labels": (o or {}).get("labels") or {}})
    return rows


def leader_record(tx, ri=None):
    rs = rounds(tx)
    idx = range(len(rs) - 1, -1, -1) if ri is None else [ri]
    for i in idx:
        for r in rs[i].get("leader_result") or []:
            if r.get("mode") != "leader":
                continue
            eo = r.get("eq_outputs") or {}
            raw = eo.get("0") if isinstance(eo, dict) else None
            if not raw:
                continue
            b = base64.b64decode(raw)
            if b[:1] != b"\x00":
                continue
            s = decode_str(b[1:])
            if s and s.startswith("{"):
                return json.loads(s)
    return None


def I(x):
    return int(x) if x not in (None, "") else None


def fee(tx):
    fa = ((tx.get("data") or {}).get("fee_accounting")) or {}
    primary = I(fa.get("primary_fee_spent"))
    msg = I(fa.get("message_fee_consumed") or 0) or 0
    return {"charged": (primary or 0) + msg if primary is not None else None,
            "paid_minus_refunded": (I(fa.get("paid_fee_value")) - I(fa.get("total_refunded")))
            if fa.get("paid_fee_value") is not None and fa.get("total_refunded") is not None else None}
