"""Independent cross-check of the headline numbers. Imports nothing from gms/ and no GenLayer SDK: its own
calldata decoder, its own cutoff arithmetic, its own Wilson interval, read straight from the raw receipts.

  E1-E3   recomputed from data/tx/*.json + data/run_log.json + the official answers in data/inputs/pmr_questions.json
  date    every leader-recorded timestamp in every round is <= the market's cutoff
  E4      seat failure rates per arm recounted (seats that walked and made no model call)
  support 10 archived evidence files: sha256 of the bytes = file name = the receipt's evidence_sha256, and a quoted
          sentence fixed in data/support_checks.json is in the file and supports the committed answer

python3 verify.py  ->  data/verify_report.json (exit 1 if any check fails)
"""
import base64
import datetime
import hashlib
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "data")


# ------------------------------------------------------------------ GenVM calldata, from the format description
def _uleb(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return v, i


def _val(b, i):
    code, i = _uleb(b, i)
    t, n = code & 7, code >> 3
    if t == 0:
        if n == 3:
            return "0x" + b[i:i + 20].hex(), i + 20
        return {0: None, 1: False, 2: True}[n], i
    if t == 1:
        return n, i
    if t == 2:
        return -n - 1, i
    if t == 3:
        return b[i:i + n].hex(), i + n
    if t == 4:
        return b[i:i + n].decode("utf-8"), i + n
    if t == 5:
        out = []
        for _ in range(n):
            v, i = _val(b, i)
            out.append(v)
        return out, i
    if t == 6:
        out = {}
        for _ in range(n):
            k, i = _uleb(b, i)
            key = b[i:i + k].decode("utf-8")
            i += k
            out[key], i = _val(b, i)
        return out, i
    raise ValueError("bad calldata type")


def decode(b64):
    if not isinstance(b64, str) or not b64:
        return None
    raw = base64.b64decode(b64)
    if raw[:1] != b"\x00":
        return None
    v, i = _val(raw, 1)
    assert i == len(raw)
    return v


def wilson_low(k, n, z=1.959964):
    if n == 0:
        return None
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def cutoff(deadline):
    y, m, d = map(int, deadline.split("-"))
    nxt = datetime.date(y, m, d) + datetime.timedelta(days=1)
    return "%04d-%02d-%02dT04:59:59Z" % (nxt.year, nxt.month, nxt.day)


def main():
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    run = json.load(open(os.path.join(D, "run_log.json")))
    official = {q["qid"]: q for q in json.load(open(os.path.join(D, "inputs", "pmr_questions.json")))
                if q["cls"] != "control_unrelated" and q["cls"] != "control_stale"}
    summ = json.load(open(os.path.join(D, "summary.json")))
    contested = {k for k, q in official.items() if q["cls"] in ("disputed", "contested_reporting")}
    check("38 markets, 13 contested", len(official) == 38 and len(contested) == 13)
    committed_rec = {}
    tx_count = sum(1 for s in run["steps"] if s.get("tx"))
    check("transactions within the 89 budget", tx_count <= 89, str(tx_count))
    check("transactions in summary", tx_count == summ["transactions"], str(tx_count))
    late, n_ts, seat = 0, 0, {"multi": [0, 0], "single": [0, 0]}
    for arm in ("multi", "single"):
        k_c = k_ok = k_cw = 0
        n = 0
        for qid, q in official.items():
            st = next((s for s in run["steps"] if s["name"] == f"resolve_{arm}_{qid}" and s.get("tx")), None)
            if not st:
                continue
            n += 1
            tx = json.load(open(os.path.join(D, "tx", st["tx"] + ".json")))
            lr = (tx.get("consensus_data") or {}).get("leader_receipt") or []
            v = next((decode(x.get("result")) for x in (lr if isinstance(lr, list) else [lr]) if isinstance(x, dict)), None) or {}
            ok = (tx.get("status") in ("ACCEPTED", "FINALIZED") and tx.get("result_name") == "MAJORITY_AGREE"
                  and v.get("status") == "OK" and v.get("outcome") in ("YES", "NO"))
            if ok:
                k_c += 1
                k_ok += v["outcome"] == q["official"]
                k_cw += (v["outcome"] != q["official"]) and qid in contested
                committed_rec[(arm, qid)] = v
            cut = cutoff(q["deadline"])
            for cr in (tx.get("consensus_history") or {}).get("consensus_results") or []:
                lead = cr.get("leader_result")
                lead = [x for x in (lead if isinstance(lead, list) else [lead]) if isinstance(x, dict)]
                lv = decode(lead[0].get("result")) if lead else None
                if isinstance(lv, dict):
                    for t in lv.get("ts") or []:
                        n_ts += 1
                        late += t > cut
                    if lv.get("cutoff") and lv["cutoff"] != cut:
                        late += 1
                if lead and lead[0].get("execution_result"):
                    seat[arm][0] += 1
                    seat[arm][1] += not ((lead[0].get("execution_stats") or {}).get("llm") or {}).get("tokens")
                if isinstance(lv, dict) and lv.get("status") == "OK":
                    for vr in cr.get("validator_results") or []:
                        if isinstance(vr, dict) and vr.get("vote") in ("agree", "disagree"):
                            seat[arm][0] += 1
                            seat[arm][1] += not ((vr.get("execution_stats") or {}).get("llm") or {}).get("tokens")
        a = summ["arms"][arm]
        check(f"{arm}: n", n == a["n"], f"{n} vs {a['n']}")
        check(f"{arm}: committed (E1 numerator)", k_c == a["committed"], f"{k_c} vs {a['committed']}")
        check(f"{arm}: correct", k_ok == a["correct"], f"{k_ok} vs {a['correct']}")
        check(f"{arm}: contested wrong (E3)", k_cw == a["contested_wrong"], f"{k_cw} vs {a['contested_wrong']}")
        lo = wilson_low(k_ok, k_c)
        check(f"{arm}: precision Wilson low (E2)", (lo is None and a["precision_ci95"][0] is None) or
              abs(lo - a["precision_ci95"][0]) < 1e-3, f"{lo} vs {a['precision_ci95'][0]}")
        e4 = a["E4_walked"]
        p = seat[arm][1] / seat[arm][0] if seat[arm][0] else 0
        check(f"{arm}: E4 seat failure rate recount", e4 and abs(p - e4["p_fail"]) < 1e-9 and seat[arm][0] == e4["seats"],
              f"{seat[arm][1]}/{seat[arm][0]} vs {e4 and e4['p_fail']}")
    h = summ["hypotheses"]
    m = summ["arms"]["multi"]
    check("E1 verdict", h["E1"]["met"] == (m["committed"] / m["n"] >= 0.70))
    check("E3 verdict", h["E3"]["met"] == (m["contested_wrong"] <= 1))
    check("date filter: no leader timestamp after its cutoff", late == 0, f"{n_ts} timestamps, {late} late")

    sup = json.load(open(os.path.join(D, "support_checks.json")))
    good = 0
    for s in sup["items"]:
        p = os.path.join(ROOT, "evidence", "sha256", s["sha256"] + ".txt")
        b = open(p, "rb").read() if os.path.exists(p) else b""
        v = committed_rec.get((s["arm"], s["qid"])) or {}
        ok = (hashlib.sha256(b).hexdigest() == s["sha256"] == v.get("evidence_sha256")
              and s["quote"] in b.decode("utf-8") and v.get("outcome") == s["supports"])
        good += ok
        check("support %s/%s" % (s["arm"], s["qid"]), ok, s["quote"][:80])
    check("10 archived snapshots re-read", len(sup["items"]) == 10 and good == 10, f"{good}/{len(sup['items'])}")
    explicit = sum(1 for s in sup["items"] if s["explicit"])
    rep = {"checks": checks, "passed": sum(c["ok"] for c in checks), "total": len(checks),
           "support_explicit": "%d of %d archived snapshots state the deciding fact" % (explicit, len(sup["items"]))}
    json.dump(rep, open(os.path.join(D, "verify_report.json"), "w"), indent=1)
    print("%d of %d checks pass" % (rep["passed"], rep["total"]))
    for c in checks:
        if not c["ok"]:
            print("FAIL", c)
    return 0 if rep["passed"] == rep["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
