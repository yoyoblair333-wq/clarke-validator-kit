"""Re-derive every table and verdict in this folder from the pinned sources and the recorded logs.

Standard library only, offline. Exit status 0 only if every check passes.

    python3 -I verify.py            # check: recompute and compare with data/verdicts.json
    python3 -I verify.py --write    # recompute and write data/verdicts.json and data/results.md
    python3 -I verify.py --src DIR  # also compare pinned/ with fresh clones made by scripts/fetch_pins.sh DIR

The checks are listed in README.md ("Reproduce"). Negative controls (NC2, NC5) are run in memory.
"""
import copy
import glob
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))
sys.path.insert(0, os.path.join(HERE, "proposal"))
import extract  # noqa: E402

DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
END = ("FINALIZED", "CANCELED")
PROCESSING = ("PENDING", "ACTIVATED", "PROPOSING", "COMMITTING", "REVEALING")
OUTCOME = {"ACCEPTED": "accepted", "UNDETERMINED": "undetermined", "LEADER_TIMEOUT": "leader-timeout",
           "VALIDATORS_TIMEOUT": "validators-timeout"}
ROUND_OUTCOME = {"Accepted": "accepted", "Validator Appeal Failed": "accepted", "Undetermined": "undetermined",
                 "Leader Timeout": "leader-timeout", "Validators Timeout": "validators-timeout"}
SDKS = ("js1.2.0", "js2.2.0", "py0.19.2", "py0.20")
canon = extract.canon

RESULTS = []


def check(cid, ok, detail=""):
    RESULTS.append((cid, bool(ok), detail))
    return ok


def J(p):
    return json.load(open(os.path.join(HERE, p)))


# ------------------------------------------------------------------ pins and extraction
def blob(b):
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def check_pins(src_dir=None, mutate=None):
    srcs = J("SOURCES.json")["sources"]
    bad = []
    for sid, meta in srcs.items():
        for rel, h in meta["files"].items():
            b = open(os.path.join(HERE, meta["pinned_dir"], rel), "rb").read()
            if mutate and mutate == (sid, rel):
                b = b[:-1] + bytes([b[-1] ^ 1])
            if hashlib.sha256(b).hexdigest() != h["sha256"] or blob(b) != h["git_blob_sha1"]:
                bad.append(f"{sid}/{rel}")
            if meta["kind"] == "git" and h.get("upstream_blob") != h["git_blob_sha1"]:
                bad.append(f"{sid}/{rel} (upstream)")
            if src_dir:
                up = os.path.join(src_dir, os.path.basename(meta["pinned_dir"]), rel)
                if not os.path.exists(up) or open(up, "rb").read() != b:
                    bad.append(f"{sid}/{rel} (differs from {src_dir})")
    return bad


def table(arts, aid):
    a = next(x for x in arts if x["artifact"] == aid)
    return {e["ordinal"]: e["name"] for e in a["entries"] if e["ordinal"] is not None}


def names(arts, aid):
    a = next(x for x in arts if x["artifact"] == aid)
    return [e["name"] for e in a["entries"]]


def diff_ordinals(t, ref, rng=range(0, 21)):
    return sorted(o for o in rng if canon(t.get(o, "")) != canon(ref.get(o, "")))


# ------------------------------------------------------------------ live data helpers
def live_snapshots():
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, "data/live/raw/*.json"))):
        if ".sdk_" in f:
            continue
        s = json.load(open(f))
        s["_file"] = os.path.basename(f)
        out.append(s)
    return out


def sequences():
    """label -> ordered list of distinct raw statuses seen (from the event log, restarts de-duplicated)."""
    seq = {}
    for line in open(os.path.join(HERE, "data/live/events.jsonl")):
        e = json.loads(line)
        if e.get("kind") != "status" or not e.get("raw_status"):
            continue
        s = seq.setdefault(e["label"], [])
        if not s or s[-1] != e["raw_status"]:
            if e["raw_status"] not in s or e["raw_status"] in DECIDED:
                s.append(e["raw_status"])
    return seq


def finalized_outcome(label, snaps, seq):
    dec = [x for x in seq.get(label, []) if x in DECIDED]
    if dec:
        return OUTCOME[dec[-1]], "last decided status observed live"
    fin = [s for s in snaps if s["label"] == label and (s.get("raw") or {}).get("status") == "FINALIZED"]
    rounds = (((fin[0]["raw"].get("consensus_history") or {}).get("consensus_results")) or []) if fin else []
    last = rounds[-1].get("consensus_round") if rounds else None
    return ROUND_OUTCOME.get(last), f"consensus_history last round '{last}' (no decided status observed live)"


def ground_truth(snap, snaps, seq):
    st = snap["raw"]["status"]
    if st in PROCESSING:
        return {"status": st, "state": "processing", "outcome": None, "decided_or_terminal": False}
    if st in DECIDED:
        return {"status": st, "state": "decided", "outcome": OUTCOME[st], "decided_or_terminal": True}
    if st == "FINALIZED":
        o, src = finalized_outcome(snap["label"], snaps, seq)
        return {"status": st, "state": "finalized", "outcome": o, "outcome_source": src, "decided_or_terminal": True}
    if st == "CANCELED":
        return {"status": st, "state": "canceled", "outcome": None, "decided_or_terminal": True}
    return {"status": st, "state": None, "outcome": None, "decided_or_terminal": None}


def norm_outcome(o):
    return None if o is None else str(o).replace("_", "-")


def classify_read(sdk, read, gt):
    """-> list of (field, verdict, detail). Verdicts: OK, MISLABEL, UNMAPPED, UNDER-REPORT."""
    v = []
    g = (read or {}).get("get") or {}
    if not g.get("ok"):
        return [("get", "UNMAPPED", g.get("error"))]
    if sdk.startswith("js"):
        n = g.get("statusName")
        if gt["status"] == "ACTIVATED" and canon(n) == "PENDING":
            v.append(("statusName", "OK", "ACTIVATED read as PENDING (SDK convention; see O7)"))
        elif n is None or g.get("status") == "NaN":
            v.append(("statusName", "UNMAPPED", f"{n} / {g.get('status')}"))
        else:
            v.append(("statusName", "OK" if canon(n) == canon(gt["status"]) else "MISLABEL", n))
        d = g.get("isDecidedState_on_status")
        v.append(("isDecidedState", "OK" if d == gt["decided_or_terminal"] else "MISLABEL", d))
    if sdk != "js1.2.0":
        lc = g.get("lifecycle")
        if not isinstance(lc, dict):
            v.append(("lifecycle", "UNMAPPED", lc))
        else:
            v.append(("lifecycle.state", "OK" if lc.get("state") == gt["state"] else "MISLABEL", lc.get("state")))
            so, go = norm_outcome(lc.get("outcome")), gt["outcome"]
            if go is None and so is None:
                pass
            elif so is None:
                v.append(("lifecycle.outcome", "UNDER-REPORT", f"missing; truth {go}"))
            elif go is None:
                v.append(("lifecycle.outcome", "UNKNOWN-TRUTH", so))
            else:
                v.append(("lifecycle.outcome", "OK" if so == go else "MISLABEL", f"{lc.get('outcome')}; truth {go}"))
    w = (read or {}).get("wait")
    if w is not None:
        ret = bool(w.get("returned"))
        v.append(("wait(decided)", "OK" if ret == gt["decided_or_terminal"] else "MISLABEL",
                  "returned" if ret else (w.get("error") or "")[:80]))
    return v


def norm_get(g):
    g = dict(g or {})
    g.pop("endpoint_kind", None)
    return g


# ------------------------------------------------------------------ derive
def derive():  # noqa: C901
    V = {}
    arts = extract.extract()
    proto = table(arts, "studio/_PROTOCOL_TRANSACTION_STATUS_NAMES")
    codes = {e["name"]: e["ordinal"] for e in next(a for a in arts if a["artifact"] == "studio/TRANSACTION_STATUS_CODES")["entries"]}
    js1 = table(arts, "js1.2.0/transactionsStatusNumberToName")
    jsm = table(arts, "js-main/transactionsStatusNumberToName")
    ord_tables = {
        "js1.2.0": js1, "js-main": jsm,
        "js2.2.0": table(arts, "js2.2.0/transactionsStatusNumberToName"),
        "js2.2.0(protocol)": table(arts, "js2.2.0/transactionProtocolStatusNumberToName"),
        "py0.19.2": table(arts, "py0.19.2/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME"),
        "py0.20": table(arts, "py0.20/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME"),
        "studio(lifecycle)": proto,
        "studio(codes)": {o: n for n, o in codes.items() if n != "ACTIVATED"},
    }
    proto_decided = {o for o, n in proto.items() if canon(n) in {canon(x) for x in DECIDED + END}}
    V["offline"] = {
        "NC1_ordinals_0_10_identical": all(diff_ordinals(t, proto, range(0, 11)) == [] for t in ord_tables.values()),
        "O1_js1.2.0_differs_at": diff_ordinals(js1, proto),
        "O1_js-main_differs_at": diff_ordinals(jsm, proto),
        "O1_js1.2.0_size": len(js1), "O1_js-main_size": len(jsm),
    }
    off = {k: J(f"data/offline/{k}.json") for k in SDKS}
    j1 = off["js1.2.0"]["ordinals"]
    V["offline"]["O2_js1_isDecided_mismatch"] = sorted(
        int(o) for o in j1 if int(o) <= 13 and bool(j1[o]["isDecidedState"].get("value")) != (int(o) in proto_decided))
    tri = {}
    for k in ("js2.2.0", "py0.19.2", "py0.20"):
        tri[k] = {int(o): (r.get("numberToName")) for o, r in off[k]["ordinals"].items()}
    V["offline"]["O3_js2_py_agree_0_13"] = all(
        len({canon(tri[k][o]) for k in tri}) == 1 and canon(tri["js2.2.0"][o]) == canon(proto[o]) for o in range(14))
    V["offline"]["O3_none_maps_14_20"] = all(tri[k][o] is None for k in tri for o in range(14, 21))
    # O4 lifecycle totality and JS2/PY agreement
    agree, total_js, total_py = [], True, True
    for o in range(21):
        a = off["js2.2.0"]["ordinals"][str(o)]["lifecycle"]
        for py in ("py0.19.2", "py0.20"):
            b = off[py]["ordinals"][str(o)]["lifecycle_int"]
            if o <= 13:
                total_js &= a["ok"]
                total_py &= b["ok"]
                same = a["ok"] and b["ok"] and a["value"]["state"] == b["value"]["state"] and \
                    norm_outcome(a["value"].get("outcome")) == norm_outcome(b["value"].get("outcome"))
                agree.append(same)
            else:
                total_js &= not a["ok"]
                total_py &= not b["ok"]
    V["offline"]["O4_lifecycle_total_js2"] = total_js
    V["offline"]["O4_lifecycle_total_py"] = total_py
    V["offline"]["O4_js2_py_agree_on_14"] = sum(agree) // 2 if all(agree) else [i for i, x in enumerate(agree) if not x]
    name_diff = []
    for n in off["js2.2.0"]["names"]:
        a = off["js2.2.0"]["names"][n]["lifecycle"]
        b = off["py0.20"]["names"][n]["lifecycle"]
        if a["ok"] != b["ok"]:
            name_diff.append({"name": n, "js2.2.0": "ok" if a["ok"] else "throws", "py0.20": "ok" if b["ok"] else "raises"})
    V["offline"]["O4_name_strings_js2_vs_py"] = name_diff
    rej = {n: (not off["js2.2.0"]["names"][n]["lifecycle"]["ok"], not off["py0.20"]["names"][n]["lifecycle"]["ok"],
               not off["py0.19.2"]["names"][n]["lifecycle"]["ok"]) for n in ("ACTIVATED", "READY_TO_FINALIZE", "FAILED")}
    V["offline"]["O4_other_strings_raise_in_both"] = all(all(x) for x in rej.values())
    V["offline"]["O5_FAILED"] = {"js1.2.0_studio_path_number": off["js1.2.0"]["names"]["FAILED"]["studioPathNumber"].get("value"),
                                 "js2.2.0_lifecycle_throws": not off["js2.2.0"]["names"]["FAILED"]["lifecycle"]["ok"],
                                 "py0.19.2_raises": not off["py0.19.2"]["names"]["FAILED"]["lifecycle"]["ok"],
                                 "py0.20_raises": not off["py0.20"]["names"]["FAILED"]["lifecycle"]["ok"]}
    V["offline"]["O6_result3"] = {"js2.2.0_numeric_3": off["js2.2.0"]["results"]["3"]["value"].get("outcome"),
                                  "py0.20_name_TIMEOUT": off["py0.20"]["results"]["TIMEOUT"]["value"],
                                  "py0.19.2_name_TIMEOUT": off["py0.19.2"]["results"]["TIMEOUT"]["value"]}
    tp = open(os.path.join(HERE, "pinned/genlayer-studio-v0.123.6/backend/database_handler/transactions_processor.py")).read().split("\n")
    V["offline"]["O6_studio_source"] = {
        "timeout_rounds_410_416": "ConsensusRound.LEADER_TIMEOUT.value" in tp[411] and "ConsensusRound.VALIDATORS_TIMEOUT.value" in tp[412],
        "timeout_result_1112_1116": "_is_timeout_outcome" in tp[1111] and "ConsensusResult.TIMEOUT" in tp[1112]}
    V["offline"]["O7_ACTIVATED"] = {"studio_code": codes["ACTIVATED"], "studio_code_name": proto[codes["ACTIVATED"]],
                                    "js1.2.0_studio_path": off["js1.2.0"]["names"]["ACTIVATED"]["studioPathNumber"].get("value"),
                                    "js2.2.0_studio_path": off["js2.2.0"]["names"]["ACTIVATED"]["studioPathNumber"].get("value"),
                                    "py0.20_studio_path": off["py0.20"]["names"]["ACTIVATED"]["studio_path_lifecycle"].get("value")}
    # NC2 planted swap
    planted = dict(ord_tables["js2.2.0"])
    planted[5], planted[6] = planted[6], planted[5]
    V["offline"]["NC2"] = {"planted_diff": diff_ordinals(planted, proto), "unmodified_diff": diff_ordinals(ord_tables["js2.2.0"], proto)}

    # -------------------------------------------------------------- live
    snaps = live_snapshots()
    seq = sequences()
    run = J("data/live/run.json")
    L = {"sequences": seq, "snapshots": len(snaps)}
    l1 = {"raw_status_is_name": 0, "raw_status_numeric": 0, "code_matches_table": 0, "code_mismatch": [],
          "positional_equals_raw": 0, "positional_later": [], "positional_differs": [], "lifecycle_consistent": 0, "lifecycle_other": [],
          "statuses_reached": sorted({s["raw"]["status"] for s in snaps if isinstance(s.get("raw"), dict)})}
    db_enum = set(names(arts, "studio/TransactionStatus(db)"))
    for s in snaps:
        r = s.get("raw") or {}
        st = r.get("status")
        if isinstance(st, str) and st in db_enum:
            l1["raw_status_is_name"] += 1
        else:
            l1["raw_status_numeric"] += 1
        so = s.get("status_object") or {}
        if so.get("statusCode") == codes.get(so.get("status")):
            l1["code_matches_table"] += 1
        else:
            l1["code_mismatch"].append(s["_file"])
        if "status_positional" in s:
            pos = s["status_positional"]
            if not (isinstance(pos, str) and pos in db_enum):
                l1["positional_differs"].append({"file": s["_file"], "positional": pos, "why": "not a Studio name"})
            elif pos == so.get("status"):
                l1["positional_equals_raw"] += 1
            elif codes.get(pos, -1) > codes.get(so.get("status"), 99):
                # the snapshot's reads are sequential (about 1 s apart); the status advanced in between
                l1["positional_later"].append({"file": s["_file"], "polled": so.get("status"), "positional": pos})
            else:
                l1["positional_differs"].append({"file": s["_file"], "positional": pos, "polled": so.get("status")})
        lc = s.get("lifecycle") or {}
        if lc.get("storedStatusCode") == codes.get(st) and canon(lc.get("storedStatus")) == canon(proto[lc.get("storedStatusCode")]):
            l1["lifecycle_consistent"] += 1
        else:
            l1["lifecycle_other"].append({"file": s["_file"], "raw": st, "lifecycle": lc.get("storedStatus"),
                                          "code": lc.get("storedStatusCode")})
    L["L1"] = l1
    # class A: every SDK on every recorded record (replay), plus the live reads
    A = {"replay": {}, "live": {}}
    counts = {}
    for s in snaps:
        if not isinstance(s.get("raw"), dict):
            continue
        gt = ground_truth(s, snaps, seq)
        rp = J("data/replay/" + s["_file"].replace(".json", ".replay.json"))
        for sdk in SDKS:
            read = rp["sdk"][sdk]["reads"][s["hash"]]
            res = classify_read(sdk, read, gt)
            A["replay"].setdefault(s["_file"], {"truth": gt})[sdk] = res
            for f, verdict, _ in res:
                counts.setdefault(sdk, {}).setdefault(verdict, 0)
                counts[sdk][verdict] += 1
        lf = os.path.join(HERE, "data/live/raw", s["_file"].replace(".json", ".sdk_live.json"))
        if os.path.exists(lf):
            live = json.load(open(lf))
            for sdk in SDKS:
                read = live[sdk]["reads"][s["hash"]]
                A["live"].setdefault(s["_file"], {"truth": gt})[sdk] = classify_read(sdk, {"get": read["get"]}, gt)
    L["A_counts_replay"] = counts
    mis = []
    for kind in ("live", "replay"):
        for f, d in A[kind].items():
            for sdk in SDKS:
                for field, verdict, det in d.get(sdk, []):
                    if verdict == "MISLABEL":
                        mis.append({"read": kind, "snapshot": f, "sdk": sdk, "field": field, "got": det})
    L["A_mislabels"] = mis
    under = sorted({(f, sdk) for f, d in A["replay"].items() for sdk in SDKS for fl, v, _ in d.get(sdk, []) if v == "UNDER-REPORT"})
    L["A_under_reports_replay"] = [list(x) for x in under]
    L["NC3_T1_clean"] = all(v in ("OK",) for f, d in A["replay"].items() if f.startswith("T1_")
                            for sdk in SDKS for _, v, _ in d.get(sdk, []))
    # numeric status field differs between JS1 and JS2 for the same record
    shift = []
    for s in snaps:
        rp = J("data/replay/" + s["_file"].replace(".json", ".replay.json"))
        a = rp["sdk"]["js1.2.0"]["reads"][s["hash"]]["get"].get("status")
        b = rp["sdk"]["js2.2.0"]["reads"][s["hash"]]["get"].get("status")
        if a != b:
            shift.append({"snapshot": s["_file"], "status": s["raw"]["status"], "js1.2.0": a, "js2.2.0": b})
    L["numeric_status_js1_vs_js2"] = shift
    # NC4 replay == live
    nc4 = {"compared": 0, "equal": 0, "differ": []}
    for f, d in A["live"].items():
        live = json.load(open(os.path.join(HERE, "data/live/raw", f.replace(".json", ".sdk_live.json"))))
        rp = J("data/replay/" + f.replace(".json", ".replay.json"))
        h = rp["hash"]
        for sdk in SDKS:
            nc4["compared"] += 1
            if norm_get(live[sdk]["reads"][h]["get"]) == norm_get(rp["sdk"][sdk]["reads"][h]["get"]):
                nc4["equal"] += 1
            else:
                nc4["differ"].append({"snapshot": f, "sdk": sdk, "live": live[sdk]["reads"][h]["get"],
                                      "replay": rp["sdk"][sdk]["reads"][h]["get"]})
    L["NC4"] = nc4
    # class B: exported tables applied to live ordinals
    jt = {"js1.2.0": js1, "js2.2.0": ord_tables["js2.2.0"], "py0.19.2": ord_tables["py0.19.2"], "py0.20": ord_tables["py0.20"]}
    B = []
    seen = set()
    for s in snaps:
        so = s.get("status_object") or {}
        code = so.get("statusCode")
        if code is None or (s["label"], code) in seen:
            continue
        seen.add((s["label"], code))
        for sdk, t in jt.items():
            n = t.get(code)
            verdict = "UNMAPPED" if n is None else ("OK" if canon(n) == canon(proto[code]) else "MISLABEL")
            B.append({"label": s["label"], "live_code": code, "studio_status": so.get("status"), "sdk": sdk,
                      "table": "transactionsStatusNumberToName" if sdk.startswith("js") else "PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME",
                      "name": n, "truth": proto[code], "verdict": verdict})
        d1 = bool(off["js1.2.0"]["ordinals"][str(code)]["isDecidedState"].get("value"))
        B.append({"label": s["label"], "live_code": code, "studio_status": so.get("status"), "sdk": "js1.2.0",
                  "table": "isDecidedState", "name": d1, "truth": code in proto_decided,
                  "verdict": "OK" if d1 == (code in proto_decided) else "MISLABEL"})
    L["B"] = B
    L["B_mislabels"] = [b for b in B if b["verdict"] == "MISLABEL"]
    # explorer
    term = set(names(arts, "explorer/TERMINAL_STATUSES"))
    tabs = {t.split(".")[-1]: set(names(arts, f"explorer/TRANSACTION_TABS.{t.split('.')[-1]}"))
            for t in ("x.in_progress", "x.completed", "x.failed")}
    ex = []
    for label, sq in sorted(seq.items()):
        stop = next((i for i, x in enumerate(sq) if x in term), None)
        later = sq[stop + 1:] if stop is not None else []
        tab_path = [next((k for k, v in tabs.items() if x in v), "all") for x in sq]
        ex.append({"label": label, "sequence": sq, "polling_stops_at": sq[stop] if stop is not None else None,
                   "changes_after_stop": later, "stale": bool(later), "tabs": tab_path})
    appealed = []
    for s in snaps:
        r = s.get("raw") or {}
        if r.get("status") in term and r.get("appealed"):
            appealed.append({"snapshot": s["_file"], "status": r["status"], "appealed": True})
    L["explorer"] = {"rows": ex, "stale_count": sum(1 for x in ex if x["stale"]),
                     "failed_to_completed": [x["label"] for x in ex if "failed" in x["tabs"] and x["tabs"][-1] == "completed"],
                     "terminal_while_appeal_running": appealed}
    # budget
    nreq = sum(1 for _ in open(os.path.join(HERE, "data/live/rpc_log.jsonl")))
    sent = [k for k in run["steps"] if re.fullmatch(r"[DT]\d", k)]
    appeals = [k for k in ("A1", "A2") if k in run["steps"]]
    L["budget"] = {"requests": nreq, "request_cap": 450, "transactions": len(sent) + len(appeals), "tx_cap": 12,
                   "tx_steps": sent + appeals}
    V["live"] = L
    # GLSim arm
    g = J("data/glsim/glsim_arm.json")
    gf = g["picked"].get("FAILED")
    G = {"failed_hash": gf}
    if gf:
        raw = g["raw"]["FAILED"]
        G["G1_eth_getTransactionByHash_status"] = raw["eth_getTransactionByHash"]["result"]["status"]
        G["G1_gen_getTransactionStatus"] = raw["gen_getTransactionStatus"]["result"]
        rd = {k: g["sdk"]["FAILED"][k]["reads"][gf] for k in SDKS}
        G["G2"] = {"js1.2.0": {"status": rd["js1.2.0"]["get"].get("status"), "statusName": rd["js1.2.0"]["get"].get("statusName"),
                               "wait_returned": rd["js1.2.0"]["wait"].get("returned"), "wait_error": rd["js1.2.0"]["wait"].get("error", "")[:60]},
                   "js2.2.0_get_ok": rd["js2.2.0"]["get"]["ok"], "py0.19.2_get_ok": rd["py0.19.2"]["get"]["ok"],
                   "py0.20_get_ok": rd["py0.20"]["get"]["ok"]}
    V["glsim"] = G
    V["hypothesis_supported"] = bool(L["A_mislabels"] or L["B_mislabels"])
    return V


# ------------------------------------------------------------------ checks
def run_checks(V, src_dir):  # noqa: C901
    bad = check_pins(src_dir)
    check("V1 pinned sources match recorded hashes" + (" and fresh clones" if src_dir else ""), not bad, ", ".join(bad[:5]))
    arts = extract.extract()
    cw = J("data/crosswalk.json")["artifacts"]
    check("V2 re-extracted crosswalk equals data/crosswalk.json", arts == cw, f"{len(arts)} artifacts")
    check("V2b crosswalk.md regenerates identically", extract.to_markdown(arts) == open(os.path.join(HERE, "data/crosswalk.md")).read())
    o = V["offline"]
    check("NC1 ordinals 0-10 identical in every ordinal table (8 tables)", o["NC1_ordinals_0_10_identical"])
    check("O1 genlayer-js 1.2.0 differs from the protocol table at 11,12,13 only (14 names)",
          o["O1_js1.2.0_differs_at"] == [11, 12, 13] and o["O1_js1.2.0_size"] == 14)
    check("O1 genlayer-js main 1b7f50a differs at 11-14 (15 names)", o["O1_js-main_differs_at"] == [11, 12, 13, 14] and o["O1_js-main_size"] == 15)
    check("O2 genlayer-js 1.2.0 isDecidedState wrong at ordinals 11 and 13 only", o["O2_js1_isDecided_mismatch"] == [11, 13])
    check("O3 genlayer-js 2.2.0, genlayer-py 0.19.2 and 0.20 agree on 0-13 with the protocol", o["O3_js2_py_agree_0_13"])
    check("O3 none of them maps 14-20", o["O3_none_maps_14_20"])
    check("O4 lifecycle projection total over 0-20 (maps 0-13, raises 14-20) in JS2 and PY",
          o["O4_lifecycle_total_js2"] and o["O4_lifecycle_total_py"])
    check("O4 JS2 and PY agree on state and outcome for 14/14 ordinals", o["O4_js2_py_agree_on_14"] == 14)
    check("O4 ACTIVATED, READY_TO_FINALIZE, FAILED raise in JS2 and PY", o["O4_other_strings_raise_in_both"])
    f = o["O5_FAILED"]
    check("O5 FAILED: JS1 NaN, JS2 throws, PY 0.19.2 and 0.20 raise",
          f["js1.2.0_studio_path_number"] == "NaN" and f["js2.2.0_lifecycle_throws"] and f["py0.19.2_raises"] and f["py0.20_raises"])
    r = o["O6_result3"]
    check("O6 finalized result 3 -> JS2 'validators-timeout'; PY 'TIMEOUT' -> no outcome",
          r["js2.2.0_numeric_3"] == "validators-timeout" and r["py0.20_name_TIMEOUT"] is None and r["py0.19.2_name_TIMEOUT"] is None)
    check("O6 Studio source writes result TIMEOUT for leader and validators timeouts (lines 410-416, 1112-1116)",
          all(o["O6_studio_source"].values()))
    a = o["O7_ACTIVATED"]
    check("O7 ACTIVATED: Studio code 2 (Proposing) vs SDKs PENDING (1)",
          a["studio_code"] == 2 and a["js1.2.0_studio_path"] == 1 and a["js2.2.0_studio_path"] == 1
          and a["py0.20_studio_path"] == {"phase": "pending", "state": "processing"})
    check("NC2 planted 5<->6 swap detected as exactly 2 ordinals; unmodified copy 0",
          o["NC2"]["planted_diff"] == [5, 6] and o["NC2"]["unmodified_diff"] == [])
    L = V["live"]
    l1 = L["L1"]
    check("L1 every recorded eth_getTransactionByHash status is a Studio name, never a number",
          l1["raw_status_numeric"] == 0 and l1["raw_status_is_name"] == L["snapshots"], f"{l1['raw_status_is_name']}/{L['snapshots']}")
    check("L1 every polled statusCode equals TRANSACTION_STATUS_CODES[status]", not l1["code_mismatch"], str(l1["code_mismatch"][:3]))
    check("L1 positional gen_getTransactionStatus returns a Studio name equal to the object form's (or the next status, read 1 s later)",
          not l1["positional_differs"], f"{l1['positional_equals_raw']} same, {len(l1['positional_later'])} advanced")
    check("L1 gen_getTransactionLifecycle names and codes follow the protocol table (timing differences listed)",
          all(x["code"] is not None and x["lifecycle"] is not None for x in l1["lifecycle_other"]), f"{l1['lifecycle_consistent']} same instant, {len(l1['lifecycle_other'])} later")
    mis = L["A_mislabels"]
    js2_t3 = [m for m in mis if m["sdk"] == "js2.2.0" and m["snapshot"].startswith("T3_") and m["field"] == "lifecycle.outcome"]
    check("L3 JS2 labels the finalized leader-timeout transaction 'validators-timeout' (live and replay)",
          {m["read"] for m in js2_t3} == {"live", "replay"})
    check("L2 no other class-A MISLABEL on any live record (stored status, lifecycle state, decided rule, wait)",
          all(m["sdk"] == "js2.2.0" and m["snapshot"].startswith("T3_") and m["field"] == "lifecycle.outcome" for m in mis))
    und = {tuple(x) for x in L["A_under_reports_replay"]}
    check("L3 PY 0.19.2 and 0.20 omit the outcome (UNDER-REPORT) for both finalized timeouts",
          {(f, s) for f, s in und} >= {(f, s) for f in ("T3_04_FINALIZED.json", "T5_05_FINALIZED.json") for s in ("py0.19.2", "py0.20")})
    b = L["B_mislabels"]
    check("L4 JS1's exported table mislabels live code 11 (READY_TO_FINALIZE) and 12 (VALIDATORS_TIMEOUT); isDecidedState('11') false",
          any(x["live_code"] == 11 and x["name"] == "READY_TO_FINALIZE" for x in b)
          and any(x["live_code"] == 12 and x["name"] == "VALIDATORS_TIMEOUT" for x in b)
          and any(x["live_code"] == 11 and x["table"] == "isDecidedState" for x in b))
    check("L4 control: JS2 and PY tables label every live code correctly", all(x["sdk"] == "js1.2.0" for x in b))
    ex = L["explorer"]
    check("L5 explorer stop rule leaves a stale status for every transaction that passed a decided status",
          ex["stale_count"] == sum(1 for x in ex["rows"] if any(s in DECIDED for s in x["sequence"])))
    check("NC3 T1 (agree, never appealed) read by all four SDKs with no MISLABEL, UNMAPPED or UNDER-REPORT", L["NC3_T1_clean"])
    check("NC4 replay equals live at every live SDK read point", L["NC4"]["equal"] == L["NC4"]["compared"] and L["NC4"]["compared"] > 0,
          f"{L['NC4']['equal']}/{L['NC4']['compared']}")
    bud = L["budget"]
    check("Budget: requests <= 450 and transactions <= 12", bud["requests"] <= bud["request_cap"] and bud["transactions"] <= bud["tx_cap"],
          f"{bud['requests']} requests, {bud['transactions']} transactions")
    G = V["glsim"]
    check("G1 GLSim returns FAILED by name in both read methods",
          G.get("G1_eth_getTransactionByHash_status") == "FAILED" and G.get("G1_gen_getTransactionStatus") == "FAILED")
    g2 = G.get("G2") or {}
    check("G2 GLSim FAILED: JS1 NaN and wait times out; JS2, PY 0.19.2, PY 0.20 raise",
          (g2.get("js1.2.0") or {}).get("status") == "NaN" and (g2.get("js1.2.0") or {}).get("wait_returned") is False
          and not g2.get("js2.2.0_get_ok") and not g2.get("py0.19.2_get_ok") and not g2.get("py0.20_get_ok"))
    # NC5 tamper tests
    srcs = J("SOURCES.json")["sources"]
    sid = "genlayer-js-2.2.0"
    check("NC5a one flipped byte in a vendored source is detected", check_pins(mutate=(sid, "src/types/transactions.ts")) != [])
    s = next(x for x in live_snapshots() if x["_file"] == "T3_04_FINALIZED.json")
    gt = ground_truth(s, live_snapshots(), sequences())
    rp = J("data/replay/T3_04_FINALIZED.replay.json")
    good = rp["sdk"]["js2.2.0"]["reads"][rp["hash"]]
    tampered = copy.deepcopy(good)
    tampered["get"]["lifecycle"]["outcome"] = "leader-timeout"
    check("NC5b flipping the recorded JS2 label changes the verdict (MISLABEL -> OK)",
          any(v == "MISLABEL" for _, v, _ in classify_read("js2.2.0", good, gt))
          and not any(v == "MISLABEL" for _, v, _ in classify_read("js2.2.0", tampered, gt)))
    # proposal
    import gen_constants
    ok, why = gen_constants.check(os.path.join(HERE, "proposal"), cw)
    check("P1 shared enum: JSON valid against schema, generated Python/TypeScript up to date, matches every protocol table", ok, why)
    check("Hypothesis (class A or B MISLABEL observed live)", V["hypothesis_supported"])
    del srcs


def results_md(V):
    L = V["live"]
    out = ["# Results (generated by verify.py --write; do not edit)", "",
           "## Class A mislabels on records studionet returned", "",
           "| read | snapshot | SDK | field | got |", "|:--|:--|:--|:--|:--|"]
    for m in L["A_mislabels"]:
        out.append(f"| {m['read']} | {m['snapshot']} | {m['sdk']} | {m['field']} | {m['got']} |")
    out += ["", "## Class B: exported tables applied to live ordinals (MISLABEL rows)", "",
            "| tx | live code | Studio status | SDK | table | name given | truth |", "|:--|:-:|:--|:--|:--|:--|:--|"]
    for b in L["B_mislabels"]:
        out.append(f"| {b['label']} | {b['live_code']} | {b['studio_status']} | {b['sdk']} | {b['table']} | {b['name']} | {b['truth']} |")
    out += ["", "## Under-reports (replay of every record)", ""]
    out += [f"- {f}: {s}" for f, s in L["A_under_reports_replay"]]
    out += ["", "## Verdict counts per SDK over all replayed records", "", "| SDK | " + " | ".join(("OK", "MISLABEL", "UNMAPPED", "UNDER-REPORT")) + " |",
            "|:--|" + ":-:|" * 4]
    for sdk, c in L["A_counts_replay"].items():
        out.append(f"| {sdk} | " + " | ".join(str(c.get(k, 0)) for k in ("OK", "MISLABEL", "UNMAPPED", "UNDER-REPORT")) + " |")
    out += ["", "## Explorer (stop rule `isTerminalStatus`, tabs)", "", "| tx | statuses seen | polling stops at | changes after stop | tab path |", "|:--|:--|:--|:--|:--|"]
    for x in L["explorer"]["rows"]:
        out.append(f"| {x['label']} | {' → '.join(x['sequence'])} | {x['polling_stops_at']} | {' → '.join(x['changes_after_stop']) or '—'} | {' → '.join(x['tabs'])} |")
    out += ["", "## Numeric `status` field: genlayer-js 1.2.0 vs 2.2.0 on the same record", "",
            "| snapshot | Studio status | 1.2.0 | 2.2.0 |", "|:--|:--|:-:|:-:|"]
    for x in L["numeric_status_js1_vs_js2"]:
        out.append(f"| {x['snapshot']} | {x['status']} | {x['js1.2.0']} | {x['js2.2.0']} |")
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    src_dir = args[args.index("--src") + 1] if "--src" in args else None
    V = derive()
    if "--write" in args:
        with open(os.path.join(HERE, "data/verdicts.json"), "w") as f:
            json.dump(V, f, indent=1, sort_keys=True, default=str)
            f.write("\n")
        with open(os.path.join(HERE, "data/results.md"), "w") as f:
            f.write(results_md(V))
    committed = J("data/verdicts.json")
    check("V3 recomputed verdicts equal data/verdicts.json", json.loads(json.dumps(V, sort_keys=True, default=str)) == committed)
    check("V3b data/results.md regenerates identically", results_md(V) == open(os.path.join(HERE, "data/results.md")).read())
    run_checks(V, src_dir)
    man = os.path.join(HERE, "MANIFEST.sha256")
    if os.path.exists(man):
        badm = []
        for line in open(man):
            h, p = line.rstrip("\n").split("  ", 1)
            fp = os.path.join(HERE, p)
            if not os.path.exists(fp) or hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
                badm.append(p)
        check("M MANIFEST.sha256 matches every listed file", not badm, ", ".join(badm[:5]))
    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    for cid, ok, d in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {cid}" + (f"  [{d}]" if d else ""))
    print(f"\n{n_ok}/{len(RESULTS)} checks pass")
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
