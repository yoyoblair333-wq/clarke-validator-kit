"""Independent receipt decoder: any studionet transaction record this kit saved -> one normal form.

The kit's studies saved transactions in at least eight shapes (raw `gen_getTransaction` dumps,
`consensus_data`-only receipts, compact per-study "tx" files, runner `run.json` steps with an embedded
receipt, per-seat re-read tables, round-only rows). This module reads all of them with its own code; it
imports nothing from any other study.

Normal form of one transaction (all keys always present; None = not in that source):
    tx:    hash, contract, sender, tx_type, created_at, created_ts, accepted_ts, finalized_ts, status,
           result_name, exec_result, rotation_count, n_rounds, appealed, leader_only, n_initial_validators,
           deposit, execution_consumed, leader_timeunits, validator_timeunits
    rounds: list of {round_idx, label, monitoring: {...} | None, seats: [seat, ...]}
    seat:  role (leader | leader_check | validator), address, configured_model, provider,
           billed_node, billed_model, tokens_in, tokens_out, vote, execution_result, processing_ms
"""
import base64
import gzip
import json
import os
import re

HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")
HASH_KEYS = ("hash", "tx_id", "tx_hash", "transaction_hash", "tx")

# a record must carry at least one of these to be a transaction (not a bare hash in a list)
MARKERS = ("consensus_history", "consensus_data", "rounds", "final_votes", "last_round", "votes",
           "validators", "result_name", "rotation_count", "lifecycle", "status_name", "current_monitoring")

VOTE_NAMES = {"agree": "agree", "disagree": "disagree", "timeout": "timeout", "idle": "idle",
              "deterministic_violation": "det_violation", "det_violation": "det_violation",
              "not_voted": "not_voted", "nondet_disagree": "disagree"}
# GenLayer consensus vote codes as used in last_round.validator_votes (Studio and the consensus contracts)
VOTE_CODES = {0: "not_voted", 1: "agree", 2: "disagree", 3: "timeout", 4: "det_violation"}

# Files whose name says they hold the testnet chain, not studionet
TESTNET_PATH = re.compile(r"(4221|bradbury|testnet|asimov|clarke)", re.I)


# ----------------------------------------------------------------------------- reading files

def read_objects(path):
    """Yield the JSON objects in a .json / .jsonl / .ndjson file, gzipped or not. Never raises."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return
    yield from objects_from_bytes(path, raw)


def is_candidate(path, size=0):
    """Is this path (relative to the kit) a file the atlas reads? Test folders are skipped: they may hold
    hand-edited receipts (fixtures)."""
    parts = path.replace("\\", "/").split("/")
    if not parts or parts[0] not in ("research", "tools", "integrations", "contracts"):
        return False
    if any(p in (".git", "node_modules", "__pycache__", "out", "cache", "tests", "test", "fixtures") for p in parts[:-1]):
        return False
    return path.endswith((".json", ".jsonl", ".ndjson", ".json.gz", ".jsonl.gz")) and size <= 80_000_000


def objects_from_bytes(name, raw):
    """Yield the JSON objects in file bytes (gunzipped first when the name ends in .gz). Never raises."""
    if name.endswith(".gz"):
        try:
            raw = gzip.decompress(raw)
        except (OSError, EOFError):
            return
    text = raw.decode("utf-8", "replace").strip()
    if not text:
        return
    try:
        yield json.loads(text)
        return
    except ValueError:
        pass
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{") or line.startswith("["):
            try:
                yield json.loads(line)
            except ValueError:
                continue


def candidate_files(kit_root, exclude=()):
    """Every JSON-ish file under research/, tools/, integrations/, contracts/ (sorted, deterministic)."""
    out = []
    for top in ("research", "tools", "integrations", "contracts"):
        base = os.path.join(kit_root, top)
        for root, dirs, files in os.walk(base):
            # test folders may hold hand-edited receipts (fixtures), so they are never read
            dirs[:] = sorted(d for d in dirs if d not in (".git", "node_modules", "__pycache__", "out", "cache",
                                                          "tests", "test", "fixtures"))
            if any(os.path.abspath(root).startswith(os.path.abspath(e)) for e in exclude):
                continue
            for f in sorted(files):
                if f.endswith((".json", ".jsonl", ".ndjson", ".json.gz", ".jsonl.gz")):
                    p = os.path.join(root, f)
                    if os.path.getsize(p) <= 80_000_000:
                        out.append(p)
    return out


def study_of(relpath):
    """'research/jury-vs-single/data/tx/0x..json' -> 'research/jury-vs-single'."""
    parts = relpath.replace("\\", "/").split("/")
    return "/".join(parts[:2]) if len(parts) >= 2 else relpath


# ----------------------------------------------------------------------------- small coercions

def _lit(x):
    """Some studies saved nested dicts as Python-repr strings; turn them back into objects."""
    if isinstance(x, str) and x[:1] in "{[":
        try:
            return json.loads(x)
        except ValueError:
            import ast
            try:
                return ast.literal_eval(x)
            except (ValueError, SyntaxError, MemoryError, RecursionError):
                return x
    return x


def to_int(x):
    if x is None or isinstance(x, bool):
        return None
    try:
        return int(str(x).strip())
    except (ValueError, TypeError):
        try:
            f = float(x)
            return int(f) if f == f else None
        except (ValueError, TypeError):
            return None


def to_float(x):
    if x is None or isinstance(x, bool):
        return None
    try:
        f = float(x)
        return f if f == f else None
    except (ValueError, TypeError):
        return None


def to_bool(x):
    if isinstance(x, bool):
        return x
    if x in (0, 1):
        return bool(x)
    if isinstance(x, str) and x.lower() in ("true", "false"):
        return x.lower() == "true"
    return None


def norm_addr(a):
    if not isinstance(a, str):
        return None
    m = ADDR_RE.search(a)
    return m.group(0).lower() if m else None


def norm_vote(v):
    if v is None:
        return None
    if isinstance(v, int) and not isinstance(v, bool):
        return VOTE_CODES.get(v)
    s = str(v).strip().lower()
    if s.isdigit():
        return VOTE_CODES.get(int(s))
    s = s.replace("votetype.", "")
    return VOTE_NAMES.get(s, s or None)


def short_model(label):
    """'policy:prd-gpt-6.1-sol', 'openai/gpt-6.1-sol', 'google/gemini-3.5-flash-lite' -> family label."""
    if not label:
        return None
    s = str(label).strip()
    s = s.split("/")[-1]
    for p in ("policy:prd-", "policy:dev-", "policy:"):
        if s.startswith(p):
            s = s[len(p):]
    s = re.sub(r"-it$", "", s)
    return s or None


MAKERS = (("gpt-oss", "OpenAI"), ("gpt", "OpenAI"), ("o3", "OpenAI"), ("o4", "OpenAI"), ("gemini", "Google"),
          ("gemma", "Google"), ("claude", "Anthropic"), ("deepseek", "DeepSeek"), ("grok", "xAI"),
          ("mistral", "Mistral"), ("kimi", "Moonshot"), ("qwen", "Alibaba"), ("glm", "Zhipu"),
          ("minimax", "MiniMax"), ("llama", "Meta"))


def maker_of(family):
    if not family:
        return None
    for p, m in MAKERS:
        if family.startswith(p):
            return m
    return "other"


def iso_to_epoch(s):
    if not isinstance(s, str) or len(s) < 19:
        return None
    from datetime import datetime, timezone
    t = s.replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(t)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


# ----------------------------------------------------------------------------- finding transactions

def tx_hash_of(d):
    for k in HASH_KEYS:
        v = d.get(k)
        if isinstance(v, str) and HASH_RE.match(v):
            return v.lower()
    return None


def is_seat_row(d):
    """A per-seat table row (one validator seat in one round), e.g. a proof-of-model seats table."""
    return ("mode" in d and "vote" in d and ("round" in d) and tx_hash_of(d) is not None
            and not any(k in d for k in ("rounds", "consensus_history", "consensus_data")))


def find_records(obj, depth=0):
    """Yield ('tx', hash, dict) and ('seat', hash, dict) found anywhere inside a JSON object."""
    if depth > 8:
        return
    if isinstance(obj, list):
        for x in obj:
            yield from find_records(x, depth + 1)
        return
    if not isinstance(obj, dict):
        return
    inner = obj.get("tx")
    if isinstance(inner, dict) and tx_hash_of(inner):
        yield from find_records(inner, depth + 1)
    h = tx_hash_of(obj)
    if h:
        if is_seat_row(obj):
            yield ("seat", h, obj)
            return
        rec = obj
        rcp = _lit(obj.get("receipt"))
        if isinstance(rcp, dict):
            rec = dict(rcp)
            rec.setdefault("hash", h)
            for k in ("result", "votes", "validators", "at", "sent_at", "decided_at"):
                if k in obj and k not in rec:
                    rec["_step_" + k] = obj[k]
        if any(k in rec for k in MARKERS):
            yield ("tx", h, rec)
    for k, v in obj.items():
        if k in ("receipt", "tx", "consensus_history", "consensus_data", "rounds", "data", "sim_config"):
            continue
        if isinstance(v, (dict, list)):
            yield from find_records(v, depth + 1)


# ----------------------------------------------------------------------------- one seat

def _node_config(s):
    nc = _lit(s.get("node_config"))
    return nc if isinstance(nc, dict) else {}


def token_bills(s):
    """execution_stats.llm.tokens -> list of (billed_node, billed_label, input, output)."""
    es = _lit(s.get("execution_stats"))
    if not isinstance(es, dict):
        return []
    llm = _lit(es.get("llm"))
    toks = llm.get("tokens") if isinstance(llm, dict) else None
    toks = _lit(toks)
    out = []
    if isinstance(toks, dict):
        for key, v in sorted(toks.items()):
            node, label = None, key
            m = re.match(r"^node-(0x[0-9a-fA-F]{40})/(.*)$", str(key))
            if m:
                node, label = m.group(1).lower(), m.group(2)
            v = _lit(v)
            if isinstance(v, dict):
                out.append((node, label, to_int(v.get("input")), to_int(v.get("output"))))
            else:
                out.append((node, label, None, to_int(v)))
    return out


def norm_seat(s, role):
    nc = _node_config(s)
    pm = _lit(nc.get("primary_model"))
    pm = pm if isinstance(pm, dict) else {}
    configured = (s.get("configured_model") or s.get("label") or pm.get("model") or nc.get("model")
                  or s.get("model"))
    provider = s.get("provider") or pm.get("provider") or nc.get("provider") or s.get("gateway")
    address = norm_addr(s.get("address") or nc.get("address") or s.get("node_address") or s.get("validator"))
    bills = token_bills(s)
    billed_node = billed_model = None
    tin = tout = None
    if bills:
        billed_node = bills[-1][0]
        billed_model = bills[-1][1]
        ins = [b[2] for b in bills if b[2] is not None]
        outs = [b[3] for b in bills if b[3] is not None]
        tin = sum(ins) if ins else None
        tout = sum(outs) if outs else None
    else:
        bm = s.get("billed_models")
        if isinstance(bm, list) and bm:
            billed_model = str(bm[-1])
        elif s.get("billed_label"):
            billed_model = str(s.get("billed_label"))
        tin = to_int(s.get("tokens_in"))
        tout = to_int(s.get("tokens_out"))
    pt = s.get("processing_time_ms")
    if pt is None:
        pt = s.get("processing_time")
    if pt is None:
        pt = s.get("processing_ms")
    mode = str(s.get("mode") or "").lower()
    if role == "leader" and mode == "validator":
        role = "leader_check"
    return {"role": role, "address": address, "configured_model": str(configured) if configured else None,
            "provider": str(provider) if provider else None, "billed_node": billed_node,
            "billed_model": billed_model, "tokens_in": tin, "tokens_out": tout,
            "n_bills": len(bills) if bills else None,
            "vote": norm_vote(s.get("vote")), "execution_result": s.get("execution_result") or s.get("execution"),
            "processing_ms": to_float(pt)}


def _as_list(x):
    x = _lit(x)
    if isinstance(x, dict):
        return [x]
    return [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []


# ----------------------------------------------------------------------------- one transaction

def rounds_of(rec):
    """-> (rounds, kind). kind says which shape the per-seat data came from."""
    ch = _lit(rec.get("consensus_history"))
    if isinstance(ch, dict) and isinstance(_lit(ch.get("consensus_results")), list):
        out = []
        for i, cr in enumerate(_lit(ch.get("consensus_results"))):
            if not isinstance(cr, dict):
                continue
            seats = [norm_seat(s, "leader") for s in _as_list(cr.get("leader_result"))]
            seats += [norm_seat(s, "validator") for s in _as_list(cr.get("validator_results"))]
            mon = _lit(cr.get("monitoring"))
            out.append({"round_idx": i, "label": cr.get("consensus_round"),
                        "monitoring": mon if isinstance(mon, dict) else None, "seats": seats})
        if out:
            return out, "raw_history"
    rr = _lit(rec.get("rounds"))
    if isinstance(rr, list) and rr and all(isinstance(r, dict) for r in rr):
        out = []
        for i, r in enumerate(rr):
            seats = [norm_seat(s, "leader") for s in _as_list(r.get("leader") or r.get("leader_result"))]
            seats += [norm_seat(s, "validator") for s in _as_list(r.get("validators") or r.get("validator_results"))]
            mon = _lit(r.get("monitoring"))
            lab = r.get("consensus_round") or r.get("round")
            out.append({"round_idx": i, "label": lab if isinstance(lab, str) else None,
                        "monitoring": mon if isinstance(mon, dict) else None, "seats": seats})
        # rounds that hold only model labels and a vote list (one runner's rounds.json)
        for r_src, r_out in zip(rr, out):
            if r_out["seats"]:
                continue
            lm = _lit(r_src.get("leader_model"))
            vm = _lit(r_src.get("validator_models"))
            vv = _lit(r_src.get("votes"))
            if isinstance(lm, list) and lm:
                r_out["seats"].append(_bare_seat("leader", model=lm[0]))
            if isinstance(vv, list):
                vm = vm if isinstance(vm, list) else []
                for j, v in enumerate(vv):
                    r_out["seats"].append(_bare_seat("validator", vote=v, model=vm[j] if j < len(vm) else None))
        if any(r["seats"] for r in out):
            return out, "compact_rounds"
        if out:
            return out, "round_labels_only"
    cd = _lit(rec.get("consensus_data"))
    if isinstance(cd, dict) and (cd.get("leader_receipt") or cd.get("validators")):
        seats = [norm_seat(s, "leader") for s in _as_list(cd.get("leader_receipt"))]
        seats += [norm_seat(s, "validator") for s in _as_list(cd.get("validators"))]
        return [{"round_idx": None, "label": None, "monitoring": None, "seats": seats}], "final_round_only"
    lr = _lit(rec.get("last_round"))
    if isinstance(lr, dict) and isinstance(lr.get("round_validators"), list):
        names = lr.get("validator_votes_name") or lr.get("validator_votes") or []
        seats = []
        li = to_int(lr.get("leader_index"))
        for j, a in enumerate(lr["round_validators"]):
            v = names[j] if j < len(names) else None
            seats.append({"role": "leader_check" if j == li else "validator", "address": norm_addr(a),
                          "configured_model": None, "provider": None, "billed_node": None, "billed_model": None,
                          "tokens_in": None, "tokens_out": None, "n_bills": None, "vote": norm_vote(v),
                          "execution_result": None, "processing_ms": None})
        return [{"round_idx": to_int(lr.get("round")), "label": None, "monitoring": None, "seats": seats}], "last_round_votes"
    fv = _lit(rec.get("final_votes") or rec.get("votes") or rec.get("_step_votes"))
    if isinstance(fv, list) and fv and all(isinstance(v, (str, int)) or v is None for v in fv):
        # a runner's step summary: final-round votes without addresses (leader's own check included)
        return [{"round_idx": None, "label": None, "monitoring": None,
                 "seats": [_bare_seat("validator", vote=v) for v in fv]}], "step_votes"
    if isinstance(fv, dict) and fv:
        seats = [{"role": "validator", "address": norm_addr(a), "configured_model": None, "provider": None,
                  "billed_node": None, "billed_model": None, "tokens_in": None, "tokens_out": None, "n_bills": None,
                  "vote": norm_vote(v), "execution_result": None, "processing_ms": None} for a, v in sorted(fv.items())]
        return [{"round_idx": None, "label": None, "monitoring": None, "seats": seats}], "final_votes_only"
    return [], ("outcome_only" if (rec.get("result_name") or rec.get("_step_result") or rec.get("result")) else "none")


def _bare_seat(role, vote=None, model=None, address=None):
    return {"role": role, "address": norm_addr(address), "configured_model": str(model) if model else None,
            "provider": None, "billed_node": None, "billed_model": None, "tokens_in": None, "tokens_out": None,
            "n_bills": None, "vote": norm_vote(vote), "execution_result": None, "processing_ms": None}


def network_hint(obj):
    """A run log's own 'network' field: True = studionet, False = a testnet, None = not stated."""
    if not isinstance(obj, dict):
        return None
    n = obj.get("network")
    if isinstance(n, dict):
        n = json.dumps(n)
    if not isinstance(n, str):
        return None
    if re.search(r"studio|61999", n, re.I):
        return True
    if re.search(r"4221|bradbury|testnet|asimov", n, re.I):
        return False
    return None


RICHNESS = {"step_votes": 1, "outcome_only": 0, "raw_history": 6, "compact_rounds": 5, "seat_rows": 4, "final_round_only": 3,
            "last_round_votes": 2, "final_votes_only": 1, "round_labels_only": 1, "none": 0}


def _mon_times(rec, rounds):
    acc = fin = None
    for r in rounds:
        m = r.get("monitoring") or {}
        a = to_float(m.get("ACCEPTED"))
        if a is not None:
            acc = a if acc is None else min(acc, a)
    for key in ("current_monitoring",):
        m = _lit(rec.get(key))
        if isinstance(m, dict):
            fin = to_float(m.get("FINALIZED"))
    ch = _lit(rec.get("consensus_history"))
    if fin is None and isinstance(ch, dict):
        m = _lit(ch.get("current_monitoring"))
        if isinstance(m, dict):
            fin = to_float(m.get("FINALIZED"))
    return acc, fin


def normalize_tx(rec):
    """One saved transaction record (any shape) -> normal form dict."""
    rounds, kind = rounds_of(rec)
    fees = _lit(rec.get("fees")) or {}
    fees = fees if isinstance(fees, dict) else {}
    cons = _lit(fees.get("consumed")) or {}
    cons = cons if isinstance(cons, dict) else {}
    lc = _lit(rec.get("lifecycle"))
    lc = lc if isinstance(lc, dict) else {}
    created_at = rec.get("created_at") if isinstance(rec.get("created_at"), str) else None
    cts = to_float(rec.get("created_timestamp"))
    if cts is None and created_at:
        cts = iso_to_epoch(created_at)
    if cts is None:
        for k in ("sent_at", "at", "_step_sent_at", "_step_at"):
            if isinstance(rec.get(k), str):
                cts = iso_to_epoch(rec[k])
                if cts is not None:
                    break
    acc, fin = _mon_times(rec, rounds)
    status = rec.get("status_name") or rec.get("status") or rec.get("final_status") or lc.get("state")
    if isinstance(status, int):
        status = None
    exec_res = rec.get("txExecutionResultName")
    if exec_res is None and rounds:
        led = [s for s in rounds[-1]["seats"] if s["role"] == "leader"]
        exec_res = led[0]["execution_result"] if led else None
    data = _lit(rec.get("data"))
    contract = (rec.get("to_address") or rec.get("recipient") or rec.get("contract_address")
                or (data.get("contract_address") if isinstance(data, dict) else None))
    n_rounds = len([r for r in rounds if r["round_idx"] is not None]) if kind in ("raw_history", "compact_rounds", "round_labels_only") else None
    result_name = rec.get("result_name") or rec.get("_step_result")
    if result_name is None and isinstance(rec.get("result"), str) and re.fullmatch(r"[A-Z_]{4,40}", rec["result"]):
        result_name = rec["result"]
    if isinstance(result_name, int):
        result_name = None
    return {
        "hash": tx_hash_of(rec), "kind": kind, "richness": RICHNESS[kind],
        "contract": norm_addr(contract) if contract else None,
        "sender": norm_addr(rec.get("from_address") or rec.get("sender")),
        "tx_type": to_int(rec.get("type")) if not isinstance(rec.get("type"), str) or str(rec.get("type")).isdigit() else None,
        "created_at": created_at, "created_ts": cts, "accepted_ts": acc, "finalized_ts": fin,
        "status": str(status).upper() if status else None,
        "result_name": str(result_name).upper() if result_name else None,
        "exec_result": exec_res, "rotation_count": to_int(rec.get("rotation_count")), "n_rounds": n_rounds,
        "appealed": to_bool(rec.get("appealed")), "leader_only": to_bool(rec.get("leader_only")),
        "n_initial_validators": to_int(rec.get("num_of_initial_validators") or rec.get("initial_validators")),
        "deposit": to_int(fees.get("deposit")), "execution_consumed": to_int(cons.get("executionConsumed")),
        "leader_timeunits": to_int(cons.get("leaderTimeunitsUsed")),
        "validator_timeunits": to_int(cons.get("validatorTimeunitsUsed")),
        "has_history": isinstance(_lit(rec.get("consensus_history")), dict),
        "rounds": rounds,
    }


def seat_rows_to_tx(h, rows):
    """Per-seat table rows for one transaction -> normal form (rounds rebuilt from the rows)."""
    by_round = {}
    for r in rows:
        by_round.setdefault(to_int(r.get("round")) or 0, []).append(r)
    rounds = []
    for i in sorted(by_round):
        seats = []
        for r in by_round[i]:
            mode = str(r.get("mode") or "").lower()
            role = "leader" if mode == "leader" else "validator"
            s = norm_seat(r, role)
            if not s["configured_model"]:
                s["configured_model"] = r.get("label")
            seats.append(s)
        rounds.append({"round_idx": i, "label": None, "monitoring": None, "seats": seats})
    created = next((r.get("created_at") for r in rows if isinstance(r.get("created_at"), str)), None)
    out = normalize_tx({"hash": h})
    out.update({"kind": "seat_rows", "richness": RICHNESS["seat_rows"], "rounds": rounds,
                "n_rounds": len(rounds), "created_at": created, "created_ts": iso_to_epoch(created)})
    return out


def decode_b64_text(b64):
    """Studio result_b64 (first byte = kind) -> short printable text, for leader outputs. Never raises."""
    try:
        raw = base64.b64decode(b64)
    except (ValueError, TypeError):
        return None
    return raw[1:].decode("utf-8", "replace")[:200]
