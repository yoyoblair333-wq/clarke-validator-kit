"""Raw transactions (data/live/transactions.jsonl.gz) -> one row per consensus round."""
import base64
import gzip
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")


def _uleb(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << s
        if x < 0x80:
            return n, i
        s += 7


def _val(b, i):
    h, i = _uleb(b, i)
    t, v = h & 7, h >> 3
    if t == 0:
        if v == 3:
            return "0x" + b[i:i + 20].hex(), i + 20
        return {0: None, 1: False, 2: True}[v], i
    if t == 1:
        return v, i
    if t == 2:
        return -v - 1, i
    if t == 3:
        return b[i:i + v], i + v
    if t == 4:
        return b[i:i + v].decode("utf-8"), i + v
    if t == 5:
        out = []
        for _ in range(v):
            x, i = _val(b, i)
            out.append(x)
        return out, i
    if t == 6:
        out = {}
        for _ in range(v):
            n, i = _uleb(b, i)
            k = b[i:i + n].decode("utf-8")
            i += n
            out[k], i = _val(b, i)
        return out, i
    raise ValueError(t)


def decode(b64):
    """-> ("return", value) | ("error", text) | (None, None)"""
    if not b64:
        return None, None
    raw = base64.b64decode(b64)
    if not raw:
        return None, None
    if raw[0] == 0:
        return "return", _val(raw, 1)[0]
    return "error", raw[1:].decode("utf-8", "replace")


def family(model) -> str:
    m = str(model or "unknown")
    if m.startswith("policy:"):
        m = m[len("policy:"):]
    if m.startswith("prd-"):
        m = m[len("prd-"):]
    if "/" in m:
        m = m.split("/", 1)[1]
    return m


def seat_model(seat) -> dict:
    toks = (((seat or {}).get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    if toks:
        return {"model": family(sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)[0]), "source": "tokens"}
    nc = (seat or {}).get("node_config") or {}
    pm = nc.get("primary_model") if isinstance(nc.get("primary_model"), dict) else {}
    m = (pm or {}).get("model") or nc.get("model")
    return {"model": family(m) if m else "unknown", "source": "configured" if m else "none"}


def classify(kind, val) -> dict:
    """Leader outcome of one round."""
    if kind == "return":
        try:
            d = json.loads(val) if isinstance(val, str) else val
        except ValueError:
            d = None
        return {"outcome": "ok", "payload": d if isinstance(d, dict) else None}
    text = str(val or "")
    if text.startswith("SFX|"):
        parts = text.split("|", 4)
        return {"outcome": "schema_failure", "stage": parts[2] if len(parts) > 2 else "",
                "codes": [c for c in (parts[3] if len(parts) > 3 else "").split(",") if c],
                "snippet": parts[4] if len(parts) > 4 else ""}
    return {"outcome": "other_error", "text": text[:300]}


def tx_rounds(tx) -> list:
    out = []
    for i, cr in enumerate((tx.get("consensus_history") or {}).get("consensus_results") or []):
        lead = None
        for s in cr.get("leader_result") or []:
            if s.get("mode") == "leader":
                lead = s
        votes = [v.get("vote") for v in cr.get("validator_results") or []]
        row = {"round_idx": i, "label": cr.get("consensus_round"), "monitoring_pending": (cr.get("monitoring") or {}).get("PENDING"),
               "monitoring_accepted": (cr.get("monitoring") or {}).get("ACCEPTED"),
               "leader_exec": (lead or {}).get("execution_result"),
               "family": seat_model(lead)["model"] if lead else None,
               "family_source": seat_model(lead)["source"] if lead else None,
               "agree": votes.count("agree"), "disagree": votes.count("disagree"),
               "timeout": votes.count("timeout"), "idle": votes.count("idle")}
        row.update(classify(*decode((lead or {}).get("result"))) if lead else {"outcome": "no_leader"})
        out.append(row)
    return out


def load_raw(path=RAW) -> dict:
    """job tag -> last raw transaction recorded for it."""
    out = {}
    if not os.path.exists(path):
        return out
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            out[r["job"]] = r["tx"]
    return out
