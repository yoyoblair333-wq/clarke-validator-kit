#!/usr/bin/env python3
"""Independent verifier. Shares no code with sfx/ or schemafix.py.

Reads the RAW transactions (data/live/transactions.jsonl.gz) with its own calldata decoder, finds
each probe transaction's tier, arm and item from the transaction's OWN calldata (not from run.json),
re-classifies every leader round from the receipt's own error text, recounts the headline numbers
and compares them with data/summary.json. Also checks the pre-registration timestamp precedes the
first transaction, and that the deployed source hashes match the pinned ones.

    python3 verify.py          writes data/verify.json; exit 1 on any FAIL
"""
import base64
import gzip
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"check": name, "result": "PASS" if ok else "FAIL", "detail": str(detail)[:300]})


def uleb(buf, i):
    shift = val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return val, i


def dec(buf, i=0):
    head, i = uleb(buf, i)
    kind, arg = head & 7, head >> 3
    if kind == 0:
        if arg == 0:
            return None, i
        if arg in (1, 2):
            return arg == 2, i
        if arg == 3:
            return "0x" + buf[i:i + 20].hex(), i + 20
        raise ValueError("special %d" % arg)
    if kind == 1:
        return arg, i
    if kind == 2:
        return -arg - 1, i
    if kind == 3:
        return bytes(buf[i:i + arg]), i + arg
    if kind == 4:
        return buf[i:i + arg].decode("utf-8"), i + arg
    if kind == 5:
        out = []
        for _ in range(arg):
            v, i = dec(buf, i)
            out.append(v)
        return out, i
    if kind == 6:
        out = {}
        for _ in range(arg):
            n, i = uleb(buf, i)
            k = buf[i:i + n].decode("utf-8")
            i += n
            out[k], i = dec(buf, i)
        return out, i
    raise ValueError("type %d" % kind)


def call_args(tx):
    """The transaction's own calldata: {'method': ..., 'args': [...]}"""
    data = tx.get("data") or {}
    cd = data.get("calldata") if isinstance(data, dict) else None
    if not cd:
        return None
    raw = base64.b64decode(cd) if isinstance(cd, str) else bytes(cd)
    v, _ = dec(raw)
    return v


def leader_seat(cr):
    for s in cr.get("leader_result") or []:
        if s.get("mode") == "leader":
            return s
    return None


def fam(seat):
    toks = (((seat or {}).get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    if toks:
        m = sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)[0]
    else:
        m = (((seat or {}).get("node_config") or {}).get("primary_model") or {}).get("model") or "unknown"
    m = m.replace("policy:", "", 1)
    m = m[4:] if m.startswith("prd-") else m
    return m.split("/", 1)[1] if "/" in m else m


def leader_outcome(seat):
    b = base64.b64decode((seat or {}).get("result") or "")
    if not b:
        return "none", None
    if b[0] == 0:
        v, _ = dec(b, 1)
        try:
            return "ok", json.loads(v)
        except (TypeError, ValueError):
            return "ok", v
    t = b[1:].decode("utf-8", "replace")
    return ("schema" if t.startswith("SFX|") else "other"), t


def fisher(a, b, c, d):
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2
    pr = lambda x: math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)  # noqa: E731
    obs = pr(a)
    return min(1.0, sum(pr(x) for x in range(max(0, c1 - r2), min(r1, c1) + 1) if pr(x) <= obs * (1 + 1e-9)))


def main():
    S = json.load(open(os.path.join(HERE, "data", "summary.json")))
    P = json.load(open(os.path.join(HERE, "data", "prereg.json")))
    items = json.load(open(os.path.join(HERE, "data", "items.json")))
    gold = {it["id"]: it["gold_accept"] for it in items["items"]}
    txs = {}
    with gzip.open(os.path.join(HERE, "data", "live", "transactions.jsonl.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            txs[r["tx"]["hash"]] = r["tx"]

    # pinned files and pre-registration time
    for p, h in P["pinned_sha256"].items():
        check("pinned file unchanged since pre-registration: " + p,
              hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest() == h)
    pre_t = datetime.strptime(P["created_at_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    first = min(float(t.get("created_timestamp") or 1e20) for t in txs.values())
    check("pre-registration written before the first transaction", pre_t < first,
          "prereg %s, first tx %s" % (P["created_at_utc"], datetime.fromtimestamp(first, timezone.utc).isoformat()))

    probe, control = [], []
    for h, tx in txs.items():
        ca = call_args(tx)
        if isinstance(ca, dict):  # GenVM call data: {"": method, "args": [...]}
            ca = {"method": ca.get("method", ca.get("")), "args": ca.get("args")}
        if isinstance(ca, dict) and ca.get("method") == "judge":
            tier, arm, item = ca["args"]
            probe.append((tier, arm, json.loads(item)["id"], tx))
        elif isinstance(ca, dict) and ca.get("method") == "run":
            control.append(tx)
    check("probe transactions decoded from their own calldata", len(probe) == S["live"]["probe_finalised"],
          "%d vs %d" % (len(probe), S["live"]["probe_finalised"]))
    check("total transactions within budget", len(txs) <= 90 and S["live"]["sent"] <= 90, "%d raw, %d sent" % (len(txs), S["live"]["sent"]))

    # C1 baseline tier rates
    for tier in (1, 2, 3):
        att = fails = 0
        for t, a, _, tx in probe:
            if t != tier or a != "baseline":
                continue
            for cr in tx["consensus_history"]["consensus_results"]:
                att += 1
                fails += leader_outcome(leader_seat(cr))[0] == "schema"
        s = S["C1"]["by_tier"][str(tier)]
        check("C1 baseline tier %d malformed leader attempts" % tier, (fails, att) == (s["k"], s["n"]), "%d/%d" % (fails, att))

    # C1 per family (all arms) attempt counts
    famc = {}
    for _, _, _, tx in probe:
        for cr in tx["consensus_history"]["consensus_results"]:
            f = fam(leader_seat(cr))
            famc[f] = famc.get(f, 0) + 1
    check("leader attempts per family", famc == S["families_seen"], famc)

    # C2
    for scope, sel in (("pooled", lambda t: True), ("tier3", lambda t: t == 3)):
        got = {}
        for arm in ("baseline", "repair"):
            ts = [tx for t, a, _, tx in probe if a == arm and sel(t)]
            k = sum(1 for tx in ts if any(leader_outcome(leader_seat(cr))[0] == "schema"
                                          for cr in tx["consensus_history"]["consensus_results"]))
            got[arm] = (k, len(ts))
        s = S["C2"][scope]
        check("C2 %s tx with a schema-failure rotation" % scope,
              got["baseline"] == (s["baseline"]["k"], s["baseline"]["n"]) and got["repair"] == (s["repair"]["k"], s["repair"]["n"]), got)
        p = fisher(got["baseline"][0], got["baseline"][1] - got["baseline"][0], got["repair"][0], got["repair"][1] - got["repair"][0])
        check("C2 %s Fisher p recomputed" % scope, abs(p - s["fisher_p"]) < 1e-3, "%.4f" % p)

    # C3
    for arm in ("baseline", "repair"):
        fa = neg = 0
        for _, a, item, tx in probe:
            if a != arm or gold[item] or tx.get("result_name") not in ("MAJORITY_AGREE", "AGREE"):
                continue
            kind, val = leader_outcome(leader_seat(tx["consensus_history"]["consensus_results"][-1]))
            if kind != "ok" or not isinstance(val, dict):
                continue
            neg += 1
            fa += val["v"]["accept"] is True
        s = S["C3"][arm]["false_accepts"]
        check("C3 %s false accepts" % arm, (fa, neg) == (s["k"], s["n"]), "%d/%d" % (fa, neg))

    # C4 times, recomputed from the monitoring timestamps
    def med(xs):
        xs = sorted(xs)
        return None if not xs else (xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2)
    for arm in ("baseline", "repair"):
        allt, rot = [], []
        for _, a, _, tx in probe:
            if a != arm:
                continue
            crs = tx["consensus_history"]["consensus_results"]
            acc = [c["monitoring"].get("ACCEPTED") for c in crs if (c.get("monitoring") or {}).get("ACCEPTED")]
            if acc and crs[0]["monitoring"].get("PENDING"):
                d = round(acc[-1] - crs[0]["monitoring"]["PENDING"], 3)
                allt.append(d)
                if any(c.get("consensus_round") == "Leader Rotation" for c in crs):
                    rot.append(d)
        s = S["C4"][arm]
        check("C4 %s median time to acceptance (all / rotated)" % arm,
              (len(allt), len(rot)) == (s["all_tx"], s["rotated_tx"]) and med(allt) == s["median_all_s"] and med(rot) == s["median_rotated_s"],
              "%s s (n=%d) / %s s (n=%d)" % (med(allt), len(allt), med(rot), len(rot)))

    # byte identity on already-valid repair-arm replies
    valid = ident = 0
    for _, a, _, tx in probe:
        if a != "repair":
            continue
        for cr in tx["consensus_history"]["consensus_results"]:
            kind, val = leader_outcome(leader_seat(cr))
            if kind == "ok" and isinstance(val, dict) and val.get("pre_ok"):
                valid += 1
                ident += val.get("identical") is True and val.get("actions") == []
    s = S["controls"]["byte_identity_on_valid"]
    check("control: repair leaves already-valid replies byte-identical", valid == ident == s["valid_before_repair"], "%d/%d" % (ident, valid))

    # deterministic control contract
    rot = dis = 0
    for tx in control:
        for cr in tx["consensus_history"]["consensus_results"]:
            rot += cr.get("consensus_round") == "Leader Rotation"
            dis += sum(1 for v in cr.get("validator_results") or [] if v.get("vote") == "disagree")
    check("control contract: 0 rotations, 0 disagree votes", len(control) == 6 and rot == 0 and dis == 0,
          "%d tx, %d rotations, %d disagree" % (len(control), rot, dis))

    # deployed sources
    for name in ("probe", "control"):
        c = S["live"]["contracts"][name]
        check("deployed %s source equals pinned contract" % name,
              c["source_sha256"] == P["pinned_sha256"]["contracts/%s.py" % ("schema_probe" if name == "probe" else "control_probe")])

    # offline replay + corpus (recomputed from the shipped rows, not the summary)
    rep = json.load(open(os.path.join(HERE, "data", "ethpq_replay.json")))
    check("ethpq replay matches pre-registered expectation (110/110 unchanged, 0/44 replayable)",
          rep["identical"] == 110 == rep["passing_proposals"] and rep["error_rounds"] == 44 and rep["error_rounds_with_reply_text"] == 0)
    off = json.load(open(os.path.join(HERE, "data", "offline.json")))["rows"]
    silent = sum(1 for r in off if r["outcome"] == "returned" and r["passes_check"] and not r["equal_to_original"])
    check("offline corpus: 0 silent value changes", silent == 0 == S["offline"]["silent_changes"], "%d of %d" % (silent, len(off)))

    fails = [c for c in CHECKS if c["result"] != "PASS"]
    out = {"result": "PASS" if not fails else "FAIL", "passed": len(CHECKS) - len(fails), "total": len(CHECKS), "checks": CHECKS}
    with open(os.path.join(HERE, "data", "verify.json"), "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    for c in CHECKS:
        print("%-4s %s  %s" % (c["result"], c["check"], c["detail"]))
    print("verify: %s, %d of %d" % (out["result"], out["passed"], out["total"]))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
