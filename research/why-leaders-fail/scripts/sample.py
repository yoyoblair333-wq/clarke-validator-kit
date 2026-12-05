"""Draw the pre-registered sample and the negative controls from Studionet (read-only). Standard library only.

  python3 -I scripts/sample.py frame      # one read: the frame size N at sampling time -> data/frame.json
  python3 -I scripts/sample.py sample     # n reads, resumable -> data/sample.jsonl
  python3 -I scripts/sample.py controls   # 20 reads -> data/controls.jsonl

Frame (PREREG.md section 2): every transaction whose created_at lies in [FROM, TO], in the order Studio's explorer
API returns them (created_at descending, backend/protocol_rpc/explorer/queries.py:399-407). Unit i of the frame is
GET /api/explorer/transactions?page=i&limit=1&from_date=FROM&to_date=TO. Indices are drawn without replacement with
random.Random(SEED).sample(range(1, N + 1), n).
"""
import base64
import hashlib
import json
import os
import random
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FROM = "2026-11-21T00:00:00+00:00"
TO = "2026-12-04T23:59:59.999999+00:00"
SEED = int(hashlib.sha256(b"why-leaders-fail/item-37/2026-12-05").hexdigest(), 16) % (2 ** 63)
N_SAMPLE = 650
STDERR_KEEP = 6000
DMF = os.path.join(os.path.dirname(os.path.dirname(HERE)), "research/direct-mode-fidelity/data/studionet.jsonl")


def q(path_params):
    return "?" + urllib.parse.urlencode(path_params)


def _leader(receipts):
    if not isinstance(receipts, list):
        return None
    for r in receipts:
        if isinstance(r, dict) and r.get("mode") == "leader":
            return r
    return receipts[0] if receipts and isinstance(receipts[0], dict) else None


def reduce_receipt(r):
    if not r:
        return None
    g = r.get("genvm_result") or {}
    pm = ((r.get("node_config") or {}).get("primary_model") or {})
    stderr = g.get("stderr") or ""
    return {
        "execution_result": r.get("execution_result"),
        "result_b64": r.get("result") if r.get("execution_result") != "SUCCESS" else (r.get("result") or "")[:8],
        "error_code": g.get("error_code"),
        "raw_error": g.get("raw_error"),
        "error_description": g.get("error_description"),
        "stderr": stderr[-STDERR_KEEP:],
        "stderr_len": len(stderr),
        "stdout_len": len(g.get("stdout") or ""),
        "calldata_b64": (r.get("calldata") or "")[:512],
        "processing_time": r.get("processing_time"),
        "model": pm.get("model"),
        "node": (r.get("node_config") or {}).get("address"),
    }


def reduce_tx(t):
    cd = t.get("consensus_data") or {}
    hist = (t.get("consensus_history") or {}).get("consensus_results") or []
    data = t.get("data") or {}
    code = data.get("contract_code") if isinstance(data, dict) else None
    code_head, code_sha = None, None
    if isinstance(code, str):
        try:
            raw = base64.b64decode(code)
            code_sha = hashlib.sha256(raw).hexdigest()
            code_head = raw[:160].decode("utf-8", "replace")
        except Exception:
            code_head = None
    return {
        "hash": t.get("hash"), "created_at": t.get("created_at"), "type": t.get("type"), "status": t.get("status"),
        "from": t.get("from_address"), "to": t.get("to_address"), "leader_only": t.get("leader_only"),
        "execution_mode": t.get("execution_mode"), "triggered_by_hash": t.get("triggered_by_hash"),
        "rotation_count": t.get("rotation_count"), "appealed": t.get("appealed"),
        "code_head": code_head, "code_sha256": code_sha,
        "leader": reduce_receipt(_leader(cd.get("leader_receipt"))),
        "rounds": [{"round": h.get("consensus_round"), "leader": reduce_receipt(_leader(h.get("leader_result")))}
                   for h in hist if isinstance(h, dict)],
    }


def load_done(path):
    done = {}
    if os.path.exists(path):
        for line in open(path):
            if line.strip():
                d = json.loads(line)
                done[d["frame_index"] if "frame_index" in d else d["hash"]] = d
    return done


def cmd_frame():
    doc, hdrs = net.explorer("/transactions" + q({"page": 1, "limit": 1, "from_date": FROM, "to_date": TO}),
                             "frame_size")
    out = {"from": FROM, "to": TO, "N": doc["pagination"]["total"], "read_at": net.time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", net.time.gmtime()), "seed": SEED, "n": N_SAMPLE}
    json.dump(out, open(os.path.join(HERE, "data", "frame.json"), "w"), indent=1)
    print(out)


def cmd_sample():
    frame = json.load(open(os.path.join(HERE, "data", "frame.json")))
    idx = random.Random(frame["seed"]).sample(range(1, frame["N"] + 1), frame["n"])
    path = os.path.join(HERE, "data", "sample.jsonl")
    done = load_done(path)
    for k, i in enumerate(idx):
        if i in done:
            continue
        doc, _ = net.explorer("/transactions" + q({"page": i, "limit": 1, "from_date": FROM, "to_date": TO}),
                              "sample")
        txs = doc.get("transactions") or []
        rec = {"frame_index": i, "draw": k, "frame_total_now": doc.get("pagination", {}).get("total")}
        rec.update(reduce_tx(txs[0]) if txs else {"hash": None, "empty_page": True})
        with open(path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
        if k % 25 == 0:
            print(f"{k}/{len(idx)} reads_used={net.reads_used()}", flush=True)


def cmd_controls():
    """NC1: the first 20 distinct SUCCESS transactions in direct-mode-fidelity's Studionet log, re-read live."""
    hashes = []
    for line in open(DMF):
        d = json.loads(line)
        r = d.get("receipt")
        if r and r.get("leader_execution_result") == "SUCCESS" and d["tx"] not in hashes:
            hashes.append(d["tx"])
        if len(hashes) == 20:
            break
    path = os.path.join(HERE, "data", "controls.jsonl")
    done = load_done(path)
    for h in hashes:
        if h in done:
            continue
        doc, _ = net.explorer("/transactions/" + h, "control")
        rec = reduce_tx(doc.get("transaction") or {})
        rec["control"] = "NC1_known_success"
        with open(path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")


if __name__ == "__main__":
    {"frame": cmd_frame, "sample": cmd_sample, "controls": cmd_controls}[sys.argv[1]]()
