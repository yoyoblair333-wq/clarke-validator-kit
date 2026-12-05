"""Re-derive every table in this folder from the recorded logs, offline, with the standard library only.

python3 -I verify.py            # check: re-derive and compare with results/conformance.json, run the controls
python3 -I verify.py --write    # (re)write results/conformance.json and results/TABLES.md from the logs

Rules implemented here are the ones frozen in PREREG.md (normalisation N1-N8, comparison and severity).
"""
import copy
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
H32 = re.compile(r"^0x[0-9a-fA-F]{64}$")
ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")
H32_IN = re.compile(r"0x[0-9a-fA-F]{64}")
ADDR_IN = re.compile(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")
TS = re.compile(r"^\d{4}-\d{2}-\d{2}T")
HEXQ = re.compile(r"^0x[0-9a-fA-F]*$")
VOLATILE = {"blockNumber", "blockHash", "number", "timestamp", "created_at", "gasUsed", "cumulativeGasUsed", "gasLimit",
            "size", "nonce", "tx_slot", "last_vote_timestamp", "timestamp_awaiting_finalization", "timestamp_appeal",
            "appeal_processing_time", "parentHash"}
CODE_KEYS = {"contract_code", "code", "contract_snapshot", "contract_state"}
VOLATILE_RESULT_METHODS = {"eth_chainId", "net_version", "eth_blockNumber"}
STATUS_KEYS = {"status", "status_name", "statusName", "result_name", "resultName", "txExecutionResultName",
               "execution_result", "vote"}
FREE_TEXT_KEYS = {"message", "stderr", "stdout", "revertReason"}


def load_jsonl(p):
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def jtype(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "list"
    return "dict"


def mask_type(v):
    t = jtype(v)
    if t == "str" and HEXQ.match(v):
        return "<hexqty>"
    return "<" + t + ">"


def norm(v, key=None):
    """N2-N7 applied recursively."""
    if key in VOLATILE:
        return mask_type(v)
    if key in CODE_KEYS and not isinstance(v, int):  # amendment A3: an integer "code" is a JSON-RPC error code (N8)
        return mask_type(v)
    if isinstance(v, dict):
        return {k: norm(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [norm(x) for x in v]
    if isinstance(v, str):
        if H32.match(v):
            return "<H32_ZERO>" if int(v, 16) == 0 else "<H32>"
        if ADDR.match(v):
            return "<ADDR_ZERO>" if int(v, 16) == 0 else "<ADDR>"
        if TS.match(v):
            return "<TS>"
        if key in FREE_TEXT_KEYS or " " in v:
            return ADDR_IN.sub("<ADDR>", H32_IN.sub("<H32>", v))
    return v


def norm_envelope(rec, method=None):
    body = copy.deepcopy(rec["response"])
    if method in VOLATILE_RESULT_METHODS and isinstance(body, dict) and "result" in body:
        body["result"] = mask_type(body["result"])
    if isinstance(body, list):
        body = [dict(b, result=mask_type(b["result"])) if isinstance(b, dict) and "result" in b else b for b in body]
    return {"http": rec["http_status"], "body": norm(body)}


def outcome_class(env):
    b = env["body"]
    if env["http"] != 200:
        return "http_%s" % env["http"]
    if isinstance(b, list):
        return "batch"
    if not isinstance(b, dict):
        return "non_json"
    if "error" in b:
        return "error"
    if b.get("result") is None:
        return "null"
    return "result"


def walk(g, s, path="", out=None):
    out = [] if out is None else out
    if jtype(g) != jtype(s):
        out.append((path or "/", "type_differs", g if not isinstance(g, (dict, list)) else jtype(g),
                    s if not isinstance(s, (dict, list)) else jtype(s)))
        return out
    if isinstance(g, dict):
        for k in sorted(set(g) | set(s)):
            p = path + "/" + k
            if k not in s:
                out.append((p, "missing_in_studionet", None, None))
            elif k not in g:
                out.append((p, "missing_in_glsim", None, None))
            else:
                walk(g[k], s[k], p, out)
    elif isinstance(g, list):
        if len(g) != len(s):
            out.append((path or "/", "length_differs", len(g), len(s)))
        for i, (a, b) in enumerate(zip(g, s)):
            walk(a, b, f"{path}/{i}", out)
    elif g != s:
        out.append((path or "/", "value_differs", g, s))
    return out


def severity(diff):
    path, kind = diff[0], diff[1]
    parts = [p for p in path.split("/") if p]
    last = parts[-1] if parts else ""
    if path in ("/http", "/outcome", "/sdk_outcome", "/sdk_exc") or path.endswith("/error/code"):
        return "HIGH"
    if path in ("/body/error", "/body/result") and kind.startswith("missing"):
        return "HIGH"
    if kind == "value_differs" and (last in STATUS_KEYS or (len(parts) >= 2 and parts[-2] == "votes")):
        return "HIGH"
    if kind in ("missing_in_glsim", "missing_in_studionet", "type_differs", "length_differs"):
        return "MEDIUM"
    return "LOW"


ORDER = {"HIGH": 3, "MEDIUM": 2, "LOW": 1, None: 0}


def compare_env(g, s):
    diffs = []
    if outcome_class(g) != outcome_class(s):
        diffs.append(("/outcome", "value_differs", outcome_class(g), outcome_class(s)))
    diffs += walk(g, s)
    return diffs


def sdk_view(rec):
    if rec is None:
        return None
    v = {"outcome": rec["outcome"], "exc": rec.get("exc")}
    if rec["outcome"] == "ok":
        v["value"] = norm(rec.get("value"))
    else:
        v["message"] = norm(rec.get("message"), "message")
    return v


def compare_sdk(g, s):
    diffs = []
    if g is None or s is None:
        return [("/sdk_outcome", "value_differs", g and g["outcome"], s and s["outcome"])]
    if g["outcome"] != s["outcome"]:
        diffs.append(("/sdk_outcome", "value_differs", g["outcome"], s["outcome"]))
    elif g["outcome"] == "throw":
        if g.get("exc") != s.get("exc"):
            diffs.append(("/sdk_exc", "value_differs", g.get("exc"), s.get("exc")))
        if g.get("message") != s.get("message"):
            diffs.append(("/message", "value_differs", g.get("message"), s.get("message")))
    else:
        v = walk(g.get("value"), s.get("value"), "/value")
        # an SDK call returning a different scalar value is HIGH (the caller sees another answer)
        diffs += [(d[0], d[1], d[2], d[3]) if not (d[0] == "/value" and d[1] == "value_differs") else
                  ("/sdk_outcome", "value_differs", d[2], d[3]) for d in v]
    return diffs


def summarise(diffs):
    sev = None
    for d in diffs:
        if ORDER[severity(d)] > ORDER[sev]:
            sev = severity(d)
    return sev


def short(v):
    s = json.dumps(v, sort_keys=True)
    return s if len(s) <= 80 else s[:77] + "..."


# ---------------------------------------------------------------------------------------------------------------


class Arm:
    def __init__(self, name, logs, results):
        self.name = name
        self.ex = {}
        self.by_label = {}
        for p in logs:
            for r in load_jsonl(os.path.join(ROOT, "data/logs", p)):
                self.by_label.setdefault(r["label"], []).append(r)
        self.sdk = {}
        for p in results:
            fp = os.path.join(ROOT, "data/results", p)
            if os.path.exists(fp):
                self.sdk.update(json.load(open(fp)).get("sdk", {}))

    def raw(self, label, method=None):
        rs = [r for r in self.by_label.get(label, []) if not method or (isinstance(r["request"], dict) and r["request"].get("method") == method)]
        return rs[-1] if rs else None

    def methods(self, label):
        out = []
        for r in self.by_label.get(label, []):
            q = r["request"]
            out.append(q.get("method") if isinstance(q, dict) else ("batch" if isinstance(q, list) else "?"))
        return out


def req_method(rec):
    q = rec["request"]
    return q.get("method") if isinstance(q, dict) else None


def probe_raw(ga, sa, label, method=None):
    g, s = ga.raw(label, method), sa.raw(label, method)
    if g is None or s is None:
        return {"probe": label, "missing": "G" if g is None else "S"}
    m = req_method(s) or req_method(g)
    d = compare_env(norm_envelope(g, m), norm_envelope(s, m))
    return {"probe": label, "method": m, "severity": summarise(d),
            "diffs": [{"path": x[0], "kind": x[1], "glsim": x[2], "studionet": x[3], "sev": severity(x)} for x in d]}


def probe_sdk(ga, sa, label):
    g, s = sdk_view(ga.sdk.get(label)), sdk_view(sa.sdk.get(label))
    if g is None or s is None:  # the call was never made on one side (an earlier step of that flow failed)
        return {"probe": label, "missing": "both" if g is None and s is None else ("G" if g is None else "S")}
    d = compare_sdk(g, s)
    return {"probe": label, "kind": "sdk", "severity": summarise(d),
            "glsim_methods": ga.methods(label), "studionet_methods": sa.methods(label),
            "diffs": [{"path": x[0], "kind": x[1], "glsim": x[2], "studionet": x[3], "sev": severity(x)} for x in d]}


def scenario_probes(sid):
    if sid.startswith("R") and sid not in ("R30",):
        return [("raw", sid)]
    if sid == "R30":
        return [("raw", "R30#1")]
    if sid == "T00":
        return [("sdk", "setup:fund")]
    if sid == "T02":
        return [("sdk", "T02:sdk")]
    if sid in ("T10", "T11", "T14", "T15"):
        return [("sdk", sid + ":sdk")]
    if sid in ("T12", "T13"):
        return [("raw", sid)]
    if sid == "T01":
        return [("sdk", "T01:sdk_wait"), ("raw", "T01:tx"), ("raw", "T01:receipt")]
    if sid == "T06":
        return [("sdk", "T06:sdk"), ("raw", "T06:tx"), ("raw", "T06:receipt"), ("raw", "T06:status")]
    if sid in ("T03", "T04", "T05", "T07", "T08", "T09", "T16"):
        p = [("sdk", sid + ":sdk"), ("raw", sid + ":tx"), ("raw", sid + ":receipt"), ("raw", sid + ":status"), ("sdk", sid + ":read")]
        if sid in ("T08", "T09"):
            p.append(("raw", sid + ":tx_late"))
        if sid == "T09":
            p += [("sdk", "T09:estimate"), ("sdk", "T09:read_late")]
        return p
    if sid == "J01":
        return [("sdk", "J01:sdk"), ("sdk", "J01:wait"), ("sdk", "J01:get")]
    if sid == "J03":
        return [("sdk", "J03:sdk"), ("sdk", "J03:wait"), ("sdk", "J03:read")]
    if sid == "J05":
        return [("sdk", "J05:sdk"), ("sdk", "J05:wait"), ("sdk", "J05:get")]
    if sid.startswith("J"):
        return [("sdk", sid + ":sdk")]
    return []


SDK_VALUE_IGNORE = {"T01:sdk", "T03:sdk", "T04:sdk", "T05:sdk", "T06:sdk", "T07:sdk", "T08:sdk", "T09:sdk", "T16:sdk",
                    "J01:sdk", "J03:sdk", "J05:sdk"}  # these return a transaction hash; only the outcome is compared


def run_pair(ga, sa, scenarios):
    rows = []
    for sc in scenarios:
        sid = sc["id"]
        probes = []
        for kind, lab in scenario_probes(sid):
            if kind == "raw":
                pr = probe_raw(ga, sa, lab)
            else:
                pr = probe_sdk(ga, sa, lab)
                if lab in SDK_VALUE_IGNORE and "diffs" in pr:
                    pr["diffs"] = [d for d in pr["diffs"] if not d["path"].startswith("/value") and
                                   not (d["path"] == "/sdk_outcome" and d["glsim"] not in ("ok", "throw"))]
                    pr["severity"] = max((d["sev"] for d in pr["diffs"]), key=lambda x: ORDER[x], default=None)
            probes.append(pr)
        present = [p for p in probes if "missing" not in p]
        if not probes or not present:
            rows.append({"id": sid, "verdict": "not_run", "probes": probes})
            continue
        sev = max((p["severity"] for p in present), key=lambda x: ORDER[x], default=None)
        rows.append({"id": sid, "layer": sc["layer"], "verdict": "match" if sev is None else "differs", "severity": sev,
                     "predicted": sc["predict"], "prediction_correct": (sev is None) == (sc["predict"] == "match"),
                     "posthoc": bool(sc.get("posthoc")),
                     "probes": probes})
    return rows


def repeat_check(sa):
    out = {}
    for i in range(1, 29):
        lab = "R%02d" % i
        if lab in ("R22", "R23", "R24"):
            continue
        a, b = sa.raw(lab), sa.raw(lab + "#2")
        if a is None or b is None:
            out[lab] = "missing"
            continue
        m = req_method(a)
        out[lab] = "stable" if not compare_env(norm_envelope(a, m), norm_envelope(b, m)) else "unstable"
    return out


def created_at_stable(arm):
    a, b = arm.raw("R30#1"), arm.raw("R30#2")
    if not a or not b:
        return None
    ra, rb = (a["response"] or {}).get("result") or {}, (b["response"] or {}).get("result") or {}
    return ra.get("created_at") == rb.get("created_at")


def method_table(rows, inventory):
    per = {}
    for r in rows:
        for p in r.get("probes", []):
            if p.get("kind") == "sdk" or "missing" in p:
                continue
            m = p.get("method")
            if not m:
                continue
            e = per.setdefault(m, {"probes": 0, "match": 0, "worst": None, "scenarios": set()})
            e["probes"] += 1
            e["scenarios"].add(r["id"])
            if p["severity"] is None:
                e["match"] += 1
            elif ORDER[p["severity"]] > ORDER[e["worst"]]:
                e["worst"] = p["severity"]
    g_reg = set(inventory["glsim_registered"])
    sdk = {x["method"]: x for x in inventory["sdk_methods"]}
    out = []
    for m in sorted(set(per) | set(sdk)):
        e = per.get(m, {"probes": 0, "match": 0, "worst": None, "scenarios": set()})
        out.append({"method": m, "sdk_called": m in sdk, "in_glsim": m in g_reg, "probes": e["probes"],
                    "probes_matching": e["match"], "worst": e["worst"], "scenarios": sorted(e["scenarios"])})
    return out


def wire_methods_glsim_rejected(arm):
    """Methods the SDKs actually sent during SDK calls that GLSim answered with -32601."""
    out = {}
    for lab, recs in arm.by_label.items():
        for r in recs:
            resp = r["response"]
            if isinstance(resp, dict) and isinstance(resp.get("error"), dict) and resp["error"].get("code") == -32601 \
                    and not re.match(r"^R\d\d", lab):
                out.setdefault(req_method(r), set()).add(lab)
    return {k: sorted(v) for k, v in sorted(out.items())}


def g_only():
    """X01-X03 verdicts from the GLSim-only logs and X02's studionet arm."""
    res = {}

    def txs(path):
        return {r["label"]: r for r in load_jsonl(os.path.join(ROOT, "data/logs", path)) if ":tx" in r["label"]}

    def deployed(rec):
        t = (rec or {}).get("response", {}).get("result") or {}
        return bool(t.get("to_address")) and int(t["to_address"], 16) != 0, \
            ((t.get("consensus_data") or {}).get("leader_receipt") or [{}])[0].get("genvm_result", {}).get("stderr", "")
    x1 = txs("G_X01.jsonl")
    ok2, err2 = deployed(x1.get("X01:tx2"))
    res["X01"] = {"glsim_later_deploy_ok": ok2, "prediction": "differs (later deploys fail)",
                  "verdict": "not reproduced" if ok2 else "reproduced", "first_deploy": deployed(x1.get("X01:tx1"))[1][:120]}
    x2 = txs("G_X02.jsonl")
    s2 = [r for r in load_jsonl(os.path.join(ROOT, "data/logs/S.jsonl")) if r["label"] == "X02:tx"]
    gok, gerr = deployed(x2.get("X02:tx"))
    sok = deployed(s2[-1])[0] if s2 else None
    res["X02"] = {"glsim_deploy_ok": gok, "glsim_stderr": gerr[:120], "studionet_deploy_ok": sok,
                  "verdict": "differs" if gok != sok else "match", "severity": "HIGH" if gok != sok else None}
    x3 = txs("G_X03.jsonl")
    a, _ = deployed(x3.get("X03:tx0"))
    b, berr = deployed(x3.get("X03:tx2"))
    res["X03"] = {"first_deploy_ok": a, "deploy_after_other_schema_ok": b, "stderr": berr[:120],
                  "verdict": "broken" if a and not b else "ok"}
    return res


def carryover():
    ref = json.load(open(os.path.join(ROOT, "data/carryover_studionet.json")))
    res = json.load(open(os.path.join(ROOT, "data/results/Gp_carry.json")))["sdk"]
    txs = {r["label"]: r for r in load_jsonl(os.path.join(ROOT, "data/logs/Gp_carry.jsonl")) if r["label"].endswith(":tx")}
    out = {}
    for cid, s in ref["cases"].items():
        t = (txs.get(f"C_{cid}:tx") or {}).get("response", {}).get("result") or {}
        lr = ((t.get("consensus_data") or {}).get("leader_receipt") or [{}])[0]
        dump = (res.get(f"C_{cid}:dump") or {}).get("value")
        g = {"execution_result": lr.get("execution_result"), "stderr": (lr.get("genvm_result") or {}).get("stderr", "")[:100],
             "dump": dump}
        s_fail = s["outcome"] != "ok"
        g_fail = g["execution_result"] == "ERROR"
        out[cid] = {"glsim": g, "studionet": {"outcome": s["outcome"], "dump": s["dump"]},
                    "direct_mode": s["direct_arm_B"],
                    "outcome_matches_studionet": s_fail == g_fail, "storage_matches_studionet": dump == s["dump"],
                    "verdict": "match" if (s_fail == g_fail and dump == s["dump"]) else "differs"}
    return out


def comparator_controls(sa):
    """PC1: the comparator must flag a removed key (MEDIUM) and a changed error code (HIGH), and ignore a hash change."""
    base = sa.raw("R09")
    err = sa.raw("R17")
    tx = sa.raw("T01:tx")
    out = {}
    m = copy.deepcopy(base)
    k = sorted(m["response"]["result"])[0]
    del m["response"]["result"][k]
    out["removed_key"] = summarise(compare_env(norm_envelope(m), norm_envelope(base))) == "MEDIUM"
    m = copy.deepcopy(err)
    m["response"]["error"]["code"] = -32000
    out["changed_error_code"] = summarise(compare_env(norm_envelope(m), norm_envelope(err))) == "HIGH"
    m = copy.deepcopy(tx)
    m["response"]["result"]["hash"] = "0x" + "12" * 32
    out["changed_hash_ignored"] = summarise(compare_env(norm_envelope(m), norm_envelope(tx))) is None
    return out


def derive():
    scen = json.load(open(os.path.join(ROOT, "prereg/scenarios.json")))["scenarios"]
    scen = [s for s in scen if s["layer"] not in ("carryover", "glsim-only")]
    scen.append({"id": "T00", "layer": "py", "predict": "differs", "posthoc": True})
    inv = json.load(open(os.path.join(ROOT, "data/method_inventory.json")))
    S = Arm("S", ["S.jsonl"], ["S_py.json", "S_js.json"])
    G = Arm("G", ["G.jsonl"], ["G_py.json", "G_js.json"])
    Gp = Arm("Gp", ["Gp.jsonl"], ["Gp_py.json", "Gp_js.json"])
    G2 = Arm("G2", ["G2.jsonl"], ["G2_py.json"])
    rows_g = run_pair(G, S, scen)
    rows_gp = run_pair(Gp, S, scen)
    raw_ids = [s for s in scen if s["layer"] == "raw" and s["id"] not in ("R22", "R23", "R24", "R29", "R30", "T12", "T13")]
    rows_g2 = run_pair(G2, S, raw_ids)
    g2_vs_g = {}
    for s in raw_ids:
        a, b = G2.raw(s["id"]), G.raw(s["id"])
        if a and b:
            m = req_method(a)
            g2_vs_g[s["id"]] = "same" if not compare_env(norm_envelope(a, m), norm_envelope(b, m)) else "differs"
    rep = repeat_check(S)
    unstable = sorted(k for k, v in rep.items() if v == "unstable")

    def tally(rows):
        scored = [r for r in rows if r["verdict"] != "not_run" and r["id"] not in unstable]
        c = {"scenarios": len(rows), "scored": len(scored), "match": sum(r["verdict"] == "match" for r in scored),
             "differs": sum(r["verdict"] == "differs" for r in scored),
             "HIGH": sum(r.get("severity") == "HIGH" for r in scored),
             "MEDIUM": sum(r.get("severity") == "MEDIUM" for r in scored),
             "LOW": sum(r.get("severity") == "LOW" for r in scored),
             "not_run": [r["id"] for r in rows if r["verdict"] == "not_run"],
             "predictions_correct": sum(1 for r in scored if r.get("prediction_correct") and not r.get("posthoc")),
             "predictions_scored": sum(1 for r in scored if "prediction_correct" in r and not r.get("posthoc"))}
        return c

    byid = {r["id"]: r for r in rows_g}
    controls = {"NC1_R01": byid["R01"]["verdict"], "NC2_R02": byid["R02"]["verdict"], "NC3_T02": byid["T02"]["verdict"],
                "NC3_T02_patched": {r["id"]: r for r in rows_gp}["T02"]["verdict"], "NC4_repeat": rep,
                "NC4_unstable": unstable, "PC1": comparator_controls(S)}
    s_sent = [r for recs in S.by_label.values() for r in recs
              if isinstance(r["request"], dict) and r["request"].get("method") == "eth_sendRawTransaction"]
    s_req = sum(len(v) for v in S.by_label.values())
    limited = sum(1 for recs in S.by_label.values() for r in recs for a in r["attempts"] if a["limited"])
    headers = sorted({json.dumps({k: v for k, v in r["headers"].items() if not k.startswith("x-ratelimit")}, sort_keys=True)
                      for recs in S.by_label.values() for r in recs})
    return {
        "arms": {"G": "GLSim aa8f27f (unpatched)", "Gp": "GLSim aa8f27f + patches/glsim-engine.patch",
                 "G2": "GLSim 0.30.2 PyPI (raw only)", "S": "studionet"},
        "summary": {"G_vs_S": tally(rows_g), "Gp_vs_S": tally(rows_gp), "G2_vs_S_raw": tally(rows_g2),
                    "G2_vs_G_raw": g2_vs_g},
        "controls": controls,
        "created_at_stable": {"G": created_at_stable(G), "S": created_at_stable(S)},
        "studionet_usage": {"requests_logged": s_req, "eth_sendRawTransaction": len(s_sent),
                            "accepted_tx_hashes": sum(1 for r in s_sent if isinstance(r["response"], dict) and "result" in r["response"]),
                            "rate_limited_attempts": limited, "response_header_sets": headers},
        "methods_G": method_table(rows_g, inv),
        "sdk_sent_methods_glsim_rejected": {"G": wire_methods_glsim_rejected(G), "Gp": wire_methods_glsim_rejected(Gp)},
        "glsim_only": g_only(),
        "carryover": carryover(),
        "rows_G": rows_g, "rows_Gp": rows_gp, "rows_G2": rows_g2,
    }


def tables_md(d):
    L = ["# Conformance tables (generated by `python3 -I verify.py --write`; do not edit)", ""]
    for key, title in (("G_vs_S", "GLSim aa8f27f vs studionet"), ("Gp_vs_S", "GLSim aa8f27f + fix patch vs studionet"),
                       ("G2_vs_S_raw", "GLSim 0.30.2 (PyPI) vs studionet, raw scenarios")):
        c = d["summary"][key]
        L.append(f"- **{title}:** {c['scored']} scored, {c['match']} match, {c['differs']} differ "
                 f"(HIGH {c['HIGH']}, MEDIUM {c['MEDIUM']}, LOW {c['LOW']}); predictions correct "
                 f"{c['predictions_correct']}/{c['predictions_scored']}; not run: {', '.join(c['not_run']) or 'none'}")
    L += ["", "## Per scenario (arm G and arm Gp against studionet)", "",
          "| Scenario | Layer | Predicted | G verdict | G severity | Gp verdict | Gp severity | First differing paths (G) |",
          "|:--|:--|:--|:--|:--|:--|:--|:--|"]
    gp = {r["id"]: r for r in d["rows_Gp"]}
    for r in d["rows_G"]:
        paths = []
        alld = sorted(((p, x) for p in r.get("probes", []) for x in p.get("diffs", [])),
                      key=lambda px: -ORDER[px[1]["sev"]])
        for p, x in alld:
            if x["sev"] in ("HIGH", "MEDIUM") and len(paths) < 3:
                    paths.append((f"{p['probe']}{x['path']} ({x['kind']}" + ("" if x["kind"].startswith("missing") else
                                 f": {short(x['glsim'])} vs {short(x['studionet'])}") + ")").replace("|", "\\|"))
        q = gp.get(r["id"], {})
        L.append(f"| {r['id']} | {r.get('layer', '')} | {r.get('predicted', '')} | {r['verdict']} | {r.get('severity') or '-'} | "
                 f"{q.get('verdict', '')} | {q.get('severity') or '-'} | {'<br>'.join(paths)} |")
    L += ["", "## Per method (arm G, raw probes)", "", "| Method | Called by an SDK | Registered in GLSim | Probes | Matching | Worst |",
          "|:--|:--|:--|--:|--:|:--|"]
    for m in d["methods_G"]:
        L.append(f"| `{m['method']}` | {'yes' if m['sdk_called'] else 'no'} | {'yes' if m['in_glsim'] else '**no**'} | "
                 f"{m['probes']} | {m['probes_matching']} | {m['worst'] or '-'} |")
    L += ["", "## Methods the SDKs sent during SDK calls that GLSim answered with -32601", ""]
    for arm, mm in d["sdk_sent_methods_glsim_rejected"].items():
        for m, labs in mm.items():
            L.append(f"- {arm}: `{m}` during {', '.join(labs)}")
    L += ["", "## Controls", "", "```", json.dumps(d["controls"], indent=1, sort_keys=True), "```", "",
          "## GLSim-only and carry-over", "", "```", json.dumps({"glsim_only": d["glsim_only"], "carryover": d["carryover"]},
                                                           indent=1, sort_keys=True), "```", ""]
    return "\n".join(L)


def manifest_ok():
    p = os.path.join(ROOT, "MANIFEST.sha256")
    if not os.path.exists(p):
        return False, "no MANIFEST.sha256"
    bad = []
    for line in open(p):
        h, f = line.rstrip("\n").split("  ", 1)
        fp = os.path.join(ROOT, f)
        if not os.path.exists(fp) or hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
            bad.append(f)
    return not bad, bad


def main():
    d = derive()
    out = os.path.join(ROOT, "results/conformance.json")
    blob = json.dumps(d, indent=1, sort_keys=True, default=sorted) + "\n"
    md = tables_md(json.loads(blob))
    if "--write" in sys.argv:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w").write(blob)
        open(os.path.join(ROOT, "results/TABLES.md"), "w").write(md)
        print("written", out)
        return
    checks = []
    checks.append(("results/conformance.json re-derived byte for byte", open(out).read() == blob))
    checks.append(("results/TABLES.md re-derived byte for byte", open(os.path.join(ROOT, "results/TABLES.md")).read() == md))
    c = d["controls"]
    checks.append(("NC1 eth_chainId matches", c["NC1_R01"] == "match"))
    checks.append(("NC2 eth_getBalance of a fresh address matches", c["NC2_R02"] == "match"))
    checks.append(("NC3 deploy-and-read value matches (GLSim aa8f27f)", c["NC3_T02"] == "match"))
    checks.append(("NC3 deploy-and-read value matches (patched GLSim)", c["NC3_T02_patched"] == "match"))
    checks.append(("NC4 studionet repeats: unstable scenarios reported and excluded", isinstance(c["NC4_unstable"], list)))
    for k, v in c["PC1"].items():
        checks.append((f"PC1 comparator control: {k}", v))
    pre = os.path.join(ROOT, "prereg/prereg.sha256")
    if os.path.exists(pre):
        ok = True
        for line in open(pre):
            h, f = line.rstrip("\n").split("  ", 1)
            ok &= hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() == h
        checks.append(("pre-registration files unchanged since the pre-registration commit", ok))
    ok, bad = manifest_ok()
    checks.append(("MANIFEST.sha256 matches every listed file", ok))
    fails = 0
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        fails += not ok
    print(f"{len(checks) - fails}/{len(checks)} checks pass")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
