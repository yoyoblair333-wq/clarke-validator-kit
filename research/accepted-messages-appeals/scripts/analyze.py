#!/usr/bin/env python3
"""Compute every pre-registered quantity from data/ (stdlib only).

    python3 scripts/analyze.py            # writes results/summary.json and results/summary.md

Inputs: data/runs.json (what was sent), data/raw/parent_<hash>.json (each parent as studionet
returned it after FINALIZED), data/raw/children/<hash>.json (each child), and
data/raw/sink_state.json / emitter_state.json (Sink.dump() and Emitter.dump() after the runs).
"""
import json
import math
import os
import statistics
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from receivers import parse_log, replay  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
ARMS = ["A0_no_appeal", "A1_kept_x1", "A2_kept_x2", "A3_flipped", "A4_cap"]


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def jload(path):
    """Read data/raw JSON stored as .json.gz (committed) or .json (fresh from run.py collect)."""
    import gzip
    if os.path.exists(path):
        return json.load(open(path))
    with gzip.open(path + ".gz", "rt") as f:
        return json.load(f)


def jexists(path):
    return os.path.exists(path) or os.path.exists(path + ".gz")


def ts(s):
    return datetime.fromisoformat(s).timestamp()


def final_items(outcome):
    return [[0, "ping:" + outcome]] + ([[1, "approve"]] if outcome == "odd" else [])


def load(root=ROOT):
    raw = os.path.join(root, "data", "raw")
    runs = json.load(open(os.path.join(root, "data", "runs.json")))
    sink = jload(os.path.join(raw, "sink_state.json"))
    emitter = jload(os.path.join(raw, "emitter_state.json"))
    parents = []
    for p in runs.get("parents", []):
        if "final_status" not in p:
            continue
        tx = jload(os.path.join(raw, f"parent_{p['tx']}.json"))
        kids = []
        for h in tx.get("triggered_transactions") or []:
            fp = os.path.join(raw, "children", f"{h}.json")
            kids.append(jload(fp) if jexists(fp) else {"hash": h, "missing": True})
        parents.append((p, tx, kids))
    return runs, sink, emitter, parents


def seq_of(tx):
    """The parent's final seq, from its return value '<seq>:<parity>' (leader receipt)."""
    lr = (tx.get("consensus_data") or {}).get("leader_receipt") or []
    lr = lr[0] if isinstance(lr, list) and lr else lr
    res = (lr or {}).get("result")
    if isinstance(res, dict):
        res = res.get("payload") or res.get("readable") or res.get("raw")
    import base64
    import re
    s = str(res)
    try:
        b = base64.b64decode(s)
        if b[:1] == b"\x00":                 # result code 0 = return, then a calldata value
            s = str(decode_calldata(b[1:]))
    except Exception:
        pass
    m = re.fullmatch(r"(\d+):(odd|even|unknown)", s)
    return (int(m.group(1)), m.group(2)) if m else (None, None)


def analyze(root=ROOT):
    runs, sink, emitter, parents = load(root)
    em_default = runs["contracts"]["emitter"]["address"]
    outcomes = {(a.lower(), int(k)): v for a, d in emitter.items() for k, v in d["outcomes"].items()}
    log = sink["log"]
    events = parse_log(log)
    # positions of Sink log entries per (emitter, seq)
    by_seq = {}
    for pos, e in enumerate(events):
        by_seq.setdefault((e["parent"].lower(), e["seq"]), []).append((pos, e))
    rows = []
    for p, tx, kids in parents:
        em = p.get("emitter", em_default).lower()
        seq, parity_ret = seq_of(tx)
        outcome = outcomes.get((em, seq)) if seq is not None else None
        fin = final_items(outcome) if outcome else []
        ev = by_seq.get((em, seq), [])
        acc = [(pos, e) for pos, e in ev if e["kind"] == "A"]
        com = [(pos, e) for pos, e in ev if e["kind"] == "F"]
        slot = {}
        for pos, e in acc:
            slot.setdefault(e["idx"], []).append(e["payload"])
        dups = sum(len(v) - len(set(v)) for v in slot.values())
        finset = {(i, pl) for i, pl in fin}
        orphans = [(e["idx"], e["payload"]) for _, e in acc if (e["idx"], e["payload"]) not in finset]
        delivered = {(e["idx"], e["payload"]) for _, e in acc}
        lost = [it for it in fin if (it[0], it[1]) not in delivered]
        c_acc = [k for k in kids if k.get("triggered_on") == "accepted"]
        c_fin = [k for k in kids if k.get("triggered_on") == "finalized"]
        rounds = [r.get("consensus_round") for r in (tx.get("consensus_history") or {}).get("consensus_results") or []]
        acc_times = [r["monitoring"].get("ACCEPTED") for r in tx["consensus_history"]["consensus_results"]
                     if r.get("monitoring", {}).get("ACCEPTED")]
        # (c) delays: accepted children grouped by created_at, matched to acceptance rounds in order
        delays = []
        groups = sorted({k["created_at"] for k in c_acc if "created_at" in k})
        for gi, g in enumerate(groups):
            if gi < len(acc_times):
                for k in c_acc:
                    if k.get("created_at") == g:
                        mon = (k.get("consensus_history") or {}).get("consensus_results") or [{}]
                        k_acc = (mon[0].get("monitoring") or {}).get("ACCEPTED")
                        delays.append({"child": k["hash"], "round": gi,
                                       "created_after_s": round(ts(g) - acc_times[gi], 3),
                                       "child_accepted_after_s": round(k_acc - acc_times[gi], 3) if k_acc else None})
        # (d) ordering: Sink execution order vs children's created_at order (per slot 0)
        in_order = None
        if len(acc) >= 2:
            # map each accepted child to its Sink entry by calldata payload order is ambiguous for
            # identical payloads; compare the sequence of payloads instead
            kid_payloads = []
            for k in sorted(c_acc, key=lambda k: (k.get("created_at", ""), k.get("nonce") or 0)):
                kid_payloads.append(child_payload(k))
            sink_payloads = [(e["idx"], e["payload"]) for _, e in acc]
            in_order = kid_payloads == sink_payloads if None not in kid_payloads else None
        commit_after_all = (bool(com) and all(pos < com[0][0] for pos, _ in acc)) if acc else None
        later = sum(1 for d in delays if d["round"] > 0)
        rows.append({
            "arm": p["arm"], "tx": p["tx"], "emitter": em, "qualifies": p.get("qualifies"), "rounds": rounds,
            "seq": seq, "final_outcome": outcome, "returned": parity_ret,
            "appeals_admitted": rounds.count("Validator Appeal Failed") + rounds.count("Validator Appeal Successful"),
            "appeal_attempts": p.get("appeals", []),
            "children_accepted": len(c_acc), "children_finalized": len(c_fin),
            "accepted_children_after_first_acceptance": later,
            "message_fee_consumed": str(((tx.get("data") or {}).get("fee_accounting") or {}).get("message_fee_consumed")),
            "message_novelty": (((tx.get("data") or {}).get("fee_accounting") or {}).get("active_message_generation") or {}).get("novelty"),
            "children_hashes": [k.get("hash") for k in kids],
            "D": {str(i): len(v) for i, v in sorted(slot.items())},
            "payloads": {str(i): v for i, v in sorted(slot.items())},
            "duplicates": dups, "orphans": orphans, "lost": lost,
            "commits": len(com), "commit_items_match": (json.loads(com[0][1]["payload"]) == fin) if com else None,
            "delays": delays, "sink_order_matches_creation": in_order, "commit_after_all_accepted": commit_after_all,
        })
    return runs, sink, emitter, events, rows


def child_payload(k):
    """(idx, payload) of a deliver() child, decoded from its calldata (GenVM calldata format)."""
    import base64
    d = (k.get("data") or {}).get("calldata")
    if not d:
        return None
    try:
        b = base64.b64decode(d)
        return decode_deliver(b)
    except Exception:
        return None


def decode_deliver(b):
    """(idx, payload) of a deliver(seq, idx, payload) call, or None."""
    o = decode_calldata(b)
    if not isinstance(o, dict) or o.get("method", o.get("")) != "deliver":   # GenVM puts the method under ""
        return None
    a = o["args"]
    return (a[1], a[2])


def decode_calldata(b):
    """Minimal GenVM calldata decoder (null/bool/address, ints, bytes, str, list, map)."""
    pos = [0]

    def uleb():
        r = s = 0
        while True:
            x = b[pos[0]]
            pos[0] += 1
            r |= (x & 0x7F) << s
            s += 7
            if not x & 0x80:
                return r

    def val():
        h = uleb()
        t, rest = h & 7, h >> 3
        if t == 0:   # special: 0 null, 1 false, 2 true, 3 address
            if rest == 3:
                pos[0] += 20
                return "addr"
            return [None, False, True][rest]
        if t == 1:
            return rest
        if t == 2:
            return -rest - 1
        if t == 3:
            v = b[pos[0]:pos[0] + rest]
            pos[0] += rest
            return bytes(v)
        if t == 4:
            v = b[pos[0]:pos[0] + rest].decode()
            pos[0] += rest
            return v
        if t == 5:
            return [val() for _ in range(rest)]
        if t == 6:
            out = {}
            for _ in range(rest):
                n = uleb()
                k = b[pos[0]:pos[0] + n].decode()
                pos[0] += n
                out[k] = val()
            return out
        raise ValueError(t)

    return val()


def summarize(rows, sink, events, emitter):
    out = {"arms": {}}
    for arm in ARMS:
        all_r = [r for r in rows if r["arm"] == arm]
        q = [r for r in all_r if r["qualifies"]]
        if not all_r:
            continue
        n = len(q)
        d0 = [r["D"].get("0", 0) for r in q]
        d1 = [r["D"].get("1", 0) for r in q]
        with_dup = sum(1 for r in q if r["duplicates"] > 0)
        with_orph = sum(1 for r in q if r["orphans"])
        one_commit = sum(1 for r in q if r["commits"] == 1 and r["children_finalized"] == 1 and r["commit_items_match"])
        appeals = sum(r["appeals_admitted"] for r in q)
        later_n = sum(r["accepted_children_after_first_acceptance"] for r in q)
        extra0 = sum(max(0, r["D"].get("0", 0) - len(set(r["payloads"].get("0", [])))) for r in q)
        out["arms"][arm] = {
            "tries": len(all_r), "qualifying": n,
            "D_slot0": d0, "D_slot1": d1,
            "mean_D_slot0": round(statistics.mean(d0), 3) if d0 else None,
            "children_accepted": [r["children_accepted"] for r in q],
            "parents_with_duplicate": [with_dup, n, wilson(with_dup, n)],
            "duplicates_total": sum(r["duplicates"] for r in q),
            "parents_with_orphan": [with_orph, n, wilson(with_orph, n)],
            "orphans_total": sum(len(r["orphans"]) for r in q),
            "lost_total": sum(len(r["lost"]) for r in q),
            "exactly_one_commit": [one_commit, n, wilson(one_commit, n)],
            "admitted_appeals": appeals,
            "re_emissions_slot0_per_appeal": [extra0, appeals, wilson(extra0, appeals) if appeals else None],
            "appeals_admitted_per_parent": [r["appeals_admitted"] for r in q],
            "message_fee_consumed_values": sorted({r["message_fee_consumed"] for r in q}),
            "accepted_children_after_first_acceptance": [later_n, appeals, wilson(later_n, appeals) if appeals else None],
        }
    kept = [r for r in rows if r["qualifies"] and r["arm"] in ("A1_kept_x1", "A2_kept_x2", "A4_cap")]
    ka = sum(r["appeals_admitted"] for r in kept)
    kl = sum(r["accepted_children_after_first_acceptance"] for r in kept)
    out["kept_appeals_combined"] = {"failed_appeals": ka, "accepted_children_created_by_them": kl,
                                    "rate_wilson95": wilson(kl, ka), "parents": len(kept)}
    # delays and ordering over all qualifying parents
    dl = [d for r in rows if r["qualifies"] for d in r["delays"]]
    c1 = [d["created_after_s"] for d in dl]
    c2 = [d["child_accepted_after_s"] for d in dl if d["child_accepted_after_s"] is not None]
    out["delay_s"] = {
        "created_after_parent_accepted": {"n": len(c1), "median": statistics.median(c1) if c1 else None,
                                          "min": min(c1) if c1 else None, "max": max(c1) if c1 else None},
        "child_accepted_after_parent_accepted": {"n": len(c2), "median": statistics.median(c2) if c2 else None,
                                                 "min": min(c2) if c2 else None, "max": max(c2) if c2 else None},
    }
    multi = [r for r in rows if r["qualifies"] and r["sink_order_matches_creation"] is not None]
    ok = sum(1 for r in multi if r["sink_order_matches_creation"])
    ca = [r for r in rows if r["qualifies"] and r["commit_after_all_accepted"] is not None]
    ok2 = sum(1 for r in ca if r["commit_after_all_accepted"])
    out["ordering"] = {"sink_order_equals_creation_order": [ok, len(multi), wilson(ok, len(multi))],
                       "commit_after_all_accepted": [ok2, len(ca), wilson(ok2, len(ca))]}
    # receivers over everything the Sink received
    mirror = replay(events)
    all_out = [v for d in emitter.values() for v in d["outcomes"].values()]
    truth_odd = sum(1 for v in all_out if v == "odd")
    committed_parents = sum(1 for e in events if e["kind"] == "F")
    st = sink["stats"]
    new_entries = [e for e, ln in zip(events, sink["log"]) if e["kind"] == "A" and ln.endswith("glonce=new")]
    slots_new = [(e["parent"], e["seq"], e["idx"]) for e in new_entries]
    applied_dups = len(slots_new) - len(set(slots_new))
    a3 = [r for r in rows if r["qualifies"] and r["arm"] == "A3_flipped"]
    out["receivers"] = {
        "sink_log_entries": len(sink["log"]),
        "accepted_deliveries": sum(1 for e in events if e["kind"] == "A"),
        "commits": committed_parents,
        "parents_with_final_outcome_odd": truth_odd,
        "parents_in_emitters": len(all_out),
        "naive_credits": sink["naive_credits"],
        "glonce_credits": sink["g_credits"],
        "glonce_stats": st,
        "glonce_duplicates_applied": applied_dups,
        "mirror_matches_contract": (mirror["naive_credits"], mirror["g_credits"], mirror["stats"])
        == (sink["naive_credits"], sink["g_credits"], st),
        "keyed_wrong_slot0_in_A3": [sum(1 for r in a3 if sink["keyed"].get(f"{r['emitter']}|{r['seq']}|0")
                                         != f"ping:{r['final_outcome']}"), len(a3)],
        "keyed_wrong_slot0_all_parents": [sum(1 for r in rows if r["final_outcome"] and sink["keyed"].get(
            f"{r['emitter']}|{r['seq']}|0") != f"ping:{r['final_outcome']}"), sum(1 for r in rows if r["final_outcome"])],
    }
    g = out["receivers"]
    g["glonce_pass"] = (g["glonce_duplicates_applied"] == 0 and g["glonce_credits"] == truth_odd
                        and g["mirror_matches_contract"] and committed_parents == len(all_out))
    return out


def main():
    runs, sink, emitter, events, rows = analyze()
    s = summarize(rows, sink, events, emitter)
    s["rows"] = rows
    s["contracts"] = runs["contracts"]
    s["sender"] = runs.get("sender")
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    json.dump(s, open(os.path.join(ROOT, "results", "summary.json"), "w"), indent=1, sort_keys=True)
    open(os.path.join(ROOT, "results", "summary.md"), "w").write(markdown(s))
    print(json.dumps({k: v for k, v in s.items() if k != "rows"}, indent=1, sort_keys=True))


def markdown(s):
    L = ["# Results (generated by scripts/analyze.py)", "",
         "| Arm | Qualifying / tries | Admitted appeals | Accepted deliveries per slot 0 / slot 1 | "
         "Accepted children created after the first acceptance | Duplicates | Parents with an orphan (95% CI) "
         "| Orphans | Lost | Exactly one finalized commit |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for a, v in s["arms"].items():
        L.append(f"| {a} | {v['qualifying']} / {v['tries']} | {v['admitted_appeals']} | "
                 f"{sorted(set(v['D_slot0']))} / {sorted(set(v['D_slot1']))} | "
                 f"{v['accepted_children_after_first_acceptance'][0]} of {v['admitted_appeals']} appeals | "
                 f"{v['duplicates_total']} | {v['parents_with_orphan'][0]}/{v['parents_with_orphan'][1]} "
                 f"{v['parents_with_orphan'][2]} | {v['orphans_total']} | {v['lost_total']} | "
                 f"{v['exactly_one_commit'][0]}/{v['exactly_one_commit'][1]} |")
    k = s["kept_appeals_combined"]
    L += ["", f"Kept-outcome appeals combined: {k['accepted_children_created_by_them']} re-sent messages in "
          f"{k['failed_appeals']} appeals over {k['parents']} parents (95% CI {k['rate_wilson95']}).", "",
          "Delay (seconds after the parent's acceptance): " + json.dumps(s["delay_s"], sort_keys=True), "",
          "Ordering: " + json.dumps(s["ordering"], sort_keys=True), "",
          "Receivers over everything the Sink received: " + json.dumps(s["receivers"], sort_keys=True), "",
          "| Arm | Parent | Rounds | Children (accepted / finalized) | Slot payloads | Orphans |", "|---|---|---|---|---|---|"]
    for r in s["rows"]:
        L.append(f"| {r['arm']}{'' if r['qualifies'] else ' (not scored)'} | `{r['tx']}` | {', '.join(r['rounds'])} | "
                 f"{r['children_accepted']} / {r['children_finalized']} | {json.dumps(r['payloads'])} | "
                 f"{json.dumps(r['orphans'])} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
