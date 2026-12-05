"""Raw studionet records -> one row per executed seat (producer side; verify.py has its own parser).

A seat is one execution in one consensus round: the leader (leader mode), the leader re-checking its
own proposal (validator mode, same address), or a validator. Its output is the 'NF-OUT ' line it
printed. Contract v2 prints sha256 and length of the full output plus its first 2000 characters;
v1 (pre-check only) printed the whole text, which Studio cuts at 5000 characters of stdout.
"""
import gzip
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
RUN = os.path.join(ROOT, "data", "live", "run.json")
TAG = "NF-OUT "


def norm_model(m):
    if not m:
        return None
    m = str(m)
    return m[len("policy:prd-"):] if m.startswith("policy:prd-") else m


def _partial_json_text(line: str):
    """Recover the 'text' value of a JSON line cut off by Studio's 5000-character stdout limit."""
    i = line.find('"text": "')
    if i < 0:
        return None
    s, out, k = line[i + 9:], [], 0
    while k < len(s):
        ch = s[k]
        if ch == '"':
            break
        if ch == "\\":
            if k + 1 >= len(s):
                break
            nxt = s[k + 1]
            if nxt == "u":
                if k + 6 > len(s):
                    break
                out.append(chr(int(s[k + 2:k + 6], 16)))
                k += 6
                continue
            out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}.get(nxt, nxt))
            k += 2
            continue
        out.append(ch)
        k += 1
    return "".join(out)


def parse_stdout(stdout: str):
    """-> dict(text, sha256, len, truncated, role) or None if the seat printed no line."""
    for line in (stdout or "").splitlines():
        if not line.startswith(TAG):
            continue
        body = line[len(TAG):]
        try:
            r = json.loads(body)
        except ValueError:
            t = _partial_json_text(body)
            return {"text": t or "", "sha256": None, "len": None, "truncated": True, "role": None}
        if "sha256" in r:
            full = r["len"] == len(r["text"])
            return {"text": r["text"], "sha256": r["sha256"], "len": r["len"], "truncated": not full,
                    "role": r.get("role")}
        t = r["text"]
        return {"text": t, "sha256": hashlib.sha256(t.encode("utf-8")).hexdigest(), "len": len(t),
                "truncated": False, "role": r.get("role")}
    return None


def _bill(es):
    toks = ((es or {}).get("llm") or {}).get("tokens") or {}
    for k, v in toks.items():
        model = k.split("/", 1)[1] if "/" in k else None
        return model, v.get("input"), v.get("output")
    return None, None, None


def address_models(tx):
    """address -> configured model, from every node_config in the record."""
    out = {}
    cd = tx.get("consensus_data") or {}
    recs = list(cd.get("leader_receipt") or []) + list(cd.get("validators") or [])
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        recs += list(e.get("leader_result") or []) + list(e.get("validator_results") or [])
    for r in recs:
        nc = r.get("node_config") or {}
        m = nc.get("model") or (nc.get("primary_model") or {}).get("model")
        if nc.get("address") and m:
            out.setdefault(nc["address"].lower(), m)
    return out


def jobs_by_hash():
    run = json.load(open(RUN, encoding="utf-8"))
    out = {}
    for arm, bucket in (("pre", "precheck"), ("main", "txs")):
        for key, rec in (run.get(bucket) or {}).items():
            if rec.get("tx"):
                out[rec["tx"].lower()] = dict(rec, key=key, arm=arm)
    return run, out


def records():
    seen = {}
    with gzip.open(RAW, "rt", encoding="utf-8") as f:
        for line in f:
            tx = json.loads(line)
            seen[tx["hash"].lower()] = tx           # a later copy of the same hash wins
    return seen


def seat_rows():
    run, jobs = jobs_by_hash()
    v2 = ((run.get("contract_v2") or {}).get("address") or "").lower()
    rows = []
    for h, tx in sorted(records().items()):
        job = jobs.get(h)
        if not job:
            continue                                 # deployments
        amap = address_models(tx)
        for ri, e in enumerate((tx.get("consensus_history") or {}).get("consensus_results") or []):
            lres = e.get("leader_result") or []
            leader_addr = next(((r.get("node_config") or {}).get("address", "").lower()
                                for r in lres if r.get("mode") == "leader"), "")
            seats = [(r, "leader" if r.get("mode") == "leader" else "leader_recheck") for r in lres]
            seats += [(r, "validator") for r in e.get("validator_results") or []]
            for si, (r, kind) in enumerate(seats):
                nc = r.get("node_config") or {}
                addr = (nc.get("address") or "").lower()
                if kind == "leader_recheck" and not addr:
                    addr = leader_addr
                billed, tin, tout = _bill(r.get("execution_stats"))
                configured = nc.get("model") or (nc.get("primary_model") or {}).get("model") or amap.get(addr)
                out = parse_stdout((r.get("genvm_result") or {}).get("stdout"))
                rows.append({
                    "tx": h, "key": job["key"], "arm": job["arm"], "pid": job["pid"], "nonce": job.get("nonce", ""),
                    "contract": "v2" if (job.get("contract") or "").lower() == v2 and v2 else "v1",
                    "round": ri, "round_label": e.get("consensus_round"), "seat": si, "kind": kind,
                    "address": addr, "leader_address": leader_addr,
                    "model": norm_model(billed or configured), "configured_model": norm_model(configured),
                    "billed": billed is not None, "vote": r.get("vote"),
                    "execution_result": r.get("execution_result"), "processing_ms": r.get("processing_time"),
                    "tokens_in": tin, "tokens_out": tout,
                    "has_output": out is not None,
                    "text": out["text"] if out else None, "sha256": out["sha256"] if out else None,
                    "len": out["len"] if out else None, "truncated": out["truncated"] if out else None,
                })
    # the leader's model, per round, for every seat of that round
    lead = {(r["tx"], r["round"]): r["model"] for r in rows if r["kind"] == "leader"}
    for r in rows:
        r["leader_model"] = lead.get((r["tx"], r["round"]))
    return rows


def compare(a, b, normalized=False):
    """True / False / None (undetermined: only a common prefix is known and it is equal)."""
    ta, tb = a["text"] or "", b["text"] or ""
    if not normalized:
        if a["sha256"] and b["sha256"]:
            return a["sha256"] == b["sha256"]
        m = min(len(ta), len(tb))
        return False if ta[:m] != tb[:m] else None
    full_a = not a["truncated"]
    full_b = not b["truncated"]
    if a["sha256"] and b["sha256"] and a["sha256"] == b["sha256"]:
        return True
    na, nb = " ".join(ta.split()), " ".join(tb.split())
    if full_a and full_b:
        return na == nb
    m = min(len(na), len(nb))
    return False if na[:m] != nb[:m] else None


def first_divergence(a: str, b: str):
    """(word index, character index) of the first difference; None if one is a prefix of the other."""
    wa, wb = a.split(), b.split()
    w = next((i for i, (x, y) in enumerate(zip(wa, wb)) if x != y), None)
    if w is None and len(wa) != len(wb):
        w = min(len(wa), len(wb))
    c = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
    if c is None and len(a) != len(b):
        c = min(len(a), len(b))
    return w, c
