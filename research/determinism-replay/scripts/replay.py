"""Replay a selection of finalized studionet transactions and write per-transaction outcomes.

Selection: every source with a block-sampled transaction, every source the static scan flags for a
replay-testable hazard, and a random draw of the rest (--random-sources, --seed), up to --limit
transactions per source evenly spaced in time, plus every block-sampled transaction.

Pass 1 (baseline): PYTHONHASHSEED=0, the transaction's own datetime, recorded eq_outputs.
Pass 2 (perturbation, on up to --perturb-limit exactly reproduced transactions per source): the same
replay with one input changed -- string-hash seed (PYTHONHASHSEED=1), the clock (+37 s) and the random
module seed. A transaction whose result or post-state changes depends on that input in its
deterministic code: confirmed by an actual replay mismatch rather than by pattern matching.

Usage: python replay.py [--workers 2]
Reads RAW_DIR/txs.jsonl.gz and RAW_DIR/block_txs.jsonl.gz; writes RAW_DIR/replay_results.jsonl and
RAW_DIR/replay_selection.json.
"""
import argparse
import base64
import gzip
import hashlib
import json
import os
import random
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.environ.get("RAW_DIR", "/tmp/determinism-raw")
CODE_SLOT_KEY = "4a4jQSeS32tqmPt8mDlwH7iwK2/H7QIoEPeDRklGhec="     # sha3(0^32 || u32le(1))
CODE_SLOT_KEY_V2 = "ugBWMHRazzAUqvFi6ZMwQDAsoL7z9W/i1zwKCPgsYQs="  # sha3(0^32 || u32le(2))
PERTURBATIONS = [
    ("hashseed_1", {"PYTHONHASHSEED": "1"}, {}),
    ("clock_plus_37s", {"PYTHONHASHSEED": "0"}, {"clock_shift_s": 37}),
    ("random_seed", {"PYTHONHASHSEED": "0"}, {"random_seed": 987654321}),
]


def iter_raw():
    """Yield (origin, record) from the crawl and the block sample; tolerates a truncated gzip tail."""
    for name, origin in (("txs.jsonl.gz", "crawl"), ("block_txs.jsonl.gz", "block_sample")):
        p = os.path.join(RAW_DIR, name)
        if not os.path.exists(p):
            continue
        try:
            with gzip.open(p, "rt") as f:
                for line in f:
                    try:
                        yield origin, json.loads(line)
                    except ValueError:
                        break
        except (EOFError, OSError):
            pass


def load_light():
    """One streaming pass. Returns (light records by hash, code text by sha). Pre-states are not kept."""
    light, codes = {}, {}
    for origin, t in iter_raw():
        h = t["hash"]
        c = code_of(t)
        if c is not None:
            k = hashlib.sha256(c.encode()).hexdigest()[:16]
            codes.setdefault(k, c)
        else:
            k = None
        if h in light:
            light[h]["sources"].add(origin)
            if k and not light[h]["code_sha"]:
                light[h]["code_sha"] = k
            continue
        t.pop("pre_state", None)
        t.pop("code_b64", None)
        t["code_sha"], t["sources"] = k, {origin}
        light[h] = t
    return light, codes


def load_full(hashes):
    """Second pass: full records (with pre-state) for the selected hashes, merged across origins."""
    out = {}
    for origin, t in iter_raw():
        if t["hash"] in hashes:
            if t["hash"] not in out or (not out[t["hash"]].get("pre_state") and t.get("pre_state")):
                out[t["hash"]] = t
    return out


def code_of(tx):
    """The exact code GenVM ran: the code slot of the pre-state (survives upgrades), or the deploy payload."""
    if tx["type"] == 1:
        return base64.b64decode(tx["code_b64"]).decode("utf-8", "replace") if tx.get("code_b64") else None
    # Older ABI (runner 1jb45...): Root.code at offset 1. Newer ABI (e.g. runner kzybg..., "v0.4.0"): offset 2.
    for key in (CODE_SLOT_KEY, CODE_SLOT_KEY_V2):
        raw = (tx.get("pre_state") or {}).get(key)
        if not raw:
            continue
        b = base64.b64decode(raw)
        n = int.from_bytes(b[:4], "little")
        body = b[4:4 + n]
        if 0 < n <= len(b) - 4 and b"\x00" not in body and body[:1] in (b"#", b"\n", b"i", b"f", b"\"", b"'"):
            return body.decode("utf-8", "replace")
    return None


def eligible(tx):
    if tx.get("status") != "FINALIZED" or tx.get("type") not in (1, 2):
        return "not a finalized deploy/call"
    if not (tx.get("leader") or {}).get("result"):
        return "no leader result stored"
    if tx.get("triggered_by"):
        return "triggered by another transaction"
    if not tx.get("code_sha"):
        return "no code at execution time"
    return None


def run_batch(groups, env_extra, perturb):
    """groups: [(source, txs)]. One interpreter replays them all; a crash only loses what had not printed."""
    env = {**os.environ, **env_extra}
    env.setdefault("PYTHONHASHSEED", "0")
    payload = {"jobs": [{"source": s, "txs": t} for s, t in groups], "sdk": "v0.2.16", "perturb": perturb}
    n = sum(len(t) for _, t in groups)
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "replay_worker.py")], input=json.dumps(payload),
                           capture_output=True, text=True, env=env, timeout=120 + 20 * n)
        stdout = p.stdout
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    out = [json.loads(l) for l in stdout.splitlines() if l.startswith("{")]
    got = {o["hash"] for o in out}
    missing = [(s, [x for x in t if x["hash"] not in got]) for s, t in groups]
    missing = [(s, t) for s, t in missing if t]
    if out and missing and len(groups) > 1:
        return out + run_batch(missing, env_extra, perturb)   # resume after the transaction that killed the worker
    for s, t in missing:
        for x in t:
            out.append({"hash": x["hash"], "status": "harness_error", "reason": "worker crashed or timed out"})
    return out


def batches(jobs, size):
    for i in range(0, len(jobs), size):
        yield jobs[i:i + size]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=4, help="max transactions replayed per source (evenly spaced in time)")
    ap.add_argument("--perturb-limit", type=int, default=2, help="max reproduced transactions per source to perturb")
    ap.add_argument("--random-sources", type=int, default=400, help="sources drawn at random (besides flagged/block-sampled)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--chunk", type=int, default=12)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    from scan import scan_source
    light, codes = load_light()
    rows, groups = [], defaultdict(list)
    for t in light.values():
        why = eligible(t)
        if why:
            rows.append({"hash": t["hash"], "status": "skipped", "reason": why})
        else:
            groups[t["code_sha"]].append(t)
    # Which sources to replay: (1) every source with a block-sampled transaction (the unbiased sample),
    # (2) every source the static scan flags for a replay-testable hazard, (3) a random draw of the rest.
    testable = {"SET_ORDER", "BUILTIN_HASH", "RANDOM", "WALL_CLOCK", "ENV_PROBE", "DEFAULT_REPR", "UNICODE_DB"}
    flagged = {k for k in groups if any(h["rule"] in testable for h in scan_source(codes[k]).get("hits", []))}
    blocky = {k for k, ts in groups.items() if any("block_sample" in t["sources"] for t in ts)}
    rest = sorted(set(groups) - flagged - blocky)
    rng = random.Random(a.seed)
    drawn = set(rng.sample(rest, min(a.random_sources, len(rest))))
    chosen = flagged | blocky | drawn
    sel, why_sel = [], {}
    for k in sorted(chosen):
        ts = sorted(groups[k], key=lambda x: x["created_at"] or "")
        keep = [t for t in ts if "block_sample" in t["sources"]]
        others = [t for t in ts if "block_sample" not in t["sources"]]
        if a.limit and len(others) > a.limit:
            step = len(others) / a.limit
            others = [others[int(i * step)] for i in range(a.limit)]
        for t in keep + others:
            sel.append(t["hash"])
            why_sel[t["hash"]] = "block_sample" if "block_sample" in t["sources"] else ("flagged" if k in flagged else "random_source")
    full = load_full(set(sel))
    jobs, bysrc = [], defaultdict(list)
    for h in sel:
        t = full[h]
        t["code_sha"] = light[h]["code_sha"]
        bysrc[t["code_sha"]].append(t)
    for k, ts in bysrc.items():
        ts.sort(key=lambda x: x["created_at"] or "")
        for i in range(0, len(ts), a.chunk):
            jobs.append((codes[k], ts[i:i + a.chunk]))
    selection = {"eligible_txs": sum(len(v) for v in groups.values()), "eligible_sources": len(groups),
                 "sources_chosen": len(chosen), "sources_flagged": len(flagged), "sources_with_block_sample_tx": len(blocky),
                 "sources_random": len(drawn), "txs_selected": len(sel), "per_source_cap": a.limit,
                 "perturb_cap": a.perturb_limit, "selected_by": dict(Counter(why_sel.values()))}
    json.dump(selection, open(os.path.join(RAW_DIR, "replay_selection.json"), "w"), indent=1)
    print(json.dumps(selection), flush=True)
    meta = {t["hash"]: t for _, ts in jobs for t in ts}
    srch = {t["hash"]: t["code_sha"] for _, ts in jobs for t in ts}

    def base(batch):
        return run_batch(batch, {"PYTHONHASHSEED": "0"}, {})

    with ThreadPoolExecutor(a.workers) as ex:
        base_out = [o for res in ex.map(base, list(batches(jobs, 25))) for o in res]
    by = {o["hash"]: o for o in base_out}
    print("baseline done", sum(1 for o in base_out if o.get("status") == "ran"), flush=True)

    # perturbation passes on transactions that reproduced exactly
    ok = {h for h, o in by.items() if o.get("status") == "ran" and o["result_match"] and o["state_match"] is not False}
    pjobs = []
    for src, ts in jobs:
        sel = [t for t in ts if t["hash"] in ok]
        if a.perturb_limit and len(sel) > a.perturb_limit:
            step = len(sel) / a.perturb_limit
            sel = [sel[int(i * step)] for i in range(a.perturb_limit)]
        if sel:
            pjobs.append((src, sel))
    work = [(name, env, pert, b) for name, env, pert in PERTURBATIONS for b in batches(pjobs, 25)]

    def pert(w):
        name, env, p, b = w
        return name, run_batch(b, env, p)

    with ThreadPoolExecutor(a.workers) as ex:
        for name, res in ex.map(pert, work):
            for o in res:
                b = by[o["hash"]]
                b.setdefault("perturb", {})[name] = (
                    "error" if o.get("status") != "ran" else
                    "same" if (o["result_sha"] == b["result_sha"] and o["state_hash"] == b["state_hash"]) else
                    "result_differs" if o["result_sha"] != b["result_sha"] and o["state_hash"] == b["state_hash"] else
                    "state_differs" if o["result_sha"] == b["result_sha"] else "both_differ")
    with open(os.path.join(RAW_DIR, "replay_results.jsonl"), "w") as f:
        for o in base_out:
            t = meta[o["hash"]]
            o.update(source_sha=srch[o["hash"]], type=t["type"], to=t["to"], created_at=t["created_at"],
                     leader_only=t.get("leader_only"), exec_result=t.get("exec_result"), selected_by=why_sel[o["hash"]])
            f.write(json.dumps(o) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("done", flush=True)


if __name__ == "__main__":
    main()
