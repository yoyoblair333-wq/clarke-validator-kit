#!/usr/bin/env python3
"""
Independent verifier. Re-derives every headline number of the README from the raw receipts
(data/tx/*.json), the send log (data/runs.jsonl) and the case files (data/cases/*.json), with no
code shared with mlc/ (own calldata decoder, own vote counting, own exact test via log-gamma),
and compares each with data/summary.json.

    python verify.py            # writes data/verify.json, exits 1 on any FAIL
"""
import base64
import glob
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
LANGS = ["en", "es", "zh", "ar", "hi", "sw"]


def calldata_string(b64):
    if not isinstance(b64, str):
        return None
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return None
    if len(raw) < 2 or raw[0] != 0:
        return None
    n, shift, i = 0, 0, 1
    while i < len(raw):
        byte = raw[i]
        n += (byte & 127) << shift
        shift += 7
        i += 1
        if byte < 128:
            break
    if n % 8 != 4:
        return None
    return raw[i:i + n // 8].decode("utf-8", "replace")


def verdict(seat):
    s = calldata_string((seat or {}).get("result_b64"))
    if s is None:
        return None
    try:
        o = json.loads(s).get("outcome")
    except Exception:
        return None
    return o if o in ("YES", "NO", "UNCLEAR", "INVALID") else None


def seats(rnd, key):
    return rnd.get(key) or []


def load():
    cases = {}
    for p in glob.glob(os.path.join(D, "cases", "*.json")):
        c = json.load(open(p, encoding="utf-8"))
        cases[c["id"]] = c
    txs = []
    for line in open(os.path.join(D, "runs.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if not r.get("tx"):
            continue
        p = os.path.join(D, "tx", r["tx"] + ".json")
        if not os.path.exists(p):
            continue
        t = json.load(open(p, encoding="utf-8"))
        if not t.get("rounds"):
            continue
        # The trimmed receipt stores decoded results; re-encode nothing: read the decoded value only
        # through the stored status/value, then re-check it against our own decoder where the raw
        # base64 is present. Trimmed files keep the decoded value, so parse that value ourselves.
        rounds = []
        for rd in t["rounds"]:
            def seatv(s):
                # decode the raw base64 result ourselves; never trust the trimmed decoded copy
                return {"vote": s.get("vote"), "outcome": verdict(s)}
            rounds.append({"leader": [seatv(s) for s in rd.get("leader") or []],
                           "validators": [seatv(s) for s in rd.get("validators") or []],
                           "mon": rd.get("monitoring") or {}})
        phase = r["job"].split("|")[0]
        final = None
        if t.get("result_name") == "MAJORITY_AGREE" and rounds[-1]["leader"]:
            final = rounds[-1]["leader"][0]["outcome"]
        m0, mN = rounds[0]["mon"], rounds[-1]["mon"]
        end = None
        for k in ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT"):
            if mN.get(k):
                end = mN[k]
                break
        r1lead = rounds[0]["leader"][0]["outcome"] if rounds[0]["leader"] else None
        txs.append({"r1lead": r1lead, "phase": phase, "case": r["case"], "lang": r["lang"], "mode": r["mode"],
                    "result": t.get("result_name"), "nrounds": len(rounds), "final": final or "NO_VERDICT",
                    "r1_dis": sum(1 for v in rounds[0]["validators"] if v["vote"] == "disagree"),
                    "dis": sum(1 for rd in rounds for v in rd["validators"] if v["vote"] == "disagree"),
                    "lat": (end - m0["PENDING"]) if end and m0.get("PENDING") else None})
    return cases, txs


def logC(n, k):
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher(a, b, c, d):
    n1, n2, k = a + b, c + d, a + c
    probs = {}
    for x in range(max(0, k - n2), min(n1, k) + 1):
        probs[x] = math.exp(logC(n1, x) + logC(n2, k - x) - logC(n1 + n2, k))
    return min(1.0, sum(p for p in probs.values() if p <= probs[a] * (1 + 1e-7)))


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def main():
    cases, txs = load()
    S = json.load(open(os.path.join(D, "summary.json"), encoding="utf-8"))
    main_ = {(t["case"], t["lang"]): t for t in txs if t["phase"] == "main"}
    clear = [c for c in cases if cases[c]["expected"]]
    checks = []

    def chk(name, derived, reported, tol=0.0):
        ok = (derived == reported) if not isinstance(derived, float) else (
            reported is not None and abs(derived - reported) <= tol)
        checks.append({"check": name, "derived": derived, "reported": reported, "status": "PASS" if ok else "FAIL"})

    for lg in LANGS:
        P = S["per_language"][lg]
        mine = [main_[(c, lg)] for c in cases if (c, lg) in main_]
        ok = sum(1 for c in clear if (c, lg) in main_ and main_[(c, lg)]["final"] == cases[c]["expected"])
        chk(f"{lg}.n_tx", len(mine), P["n_tx"])
        chk(f"{lg}.clear_correct", ok, P["clear_correct"])
        chk(f"{lg}.r1_leader_correct", sum(1 for c in clear if (c, lg) in main_
                                            and main_[(c, lg)]["r1lead"] == cases[c]["expected"]), P["r1_leader_correct"])
        chk(f"{lg}.not_majority_timeout", sum(1 for t in mine if t["result"] == "TIMEOUT"), P["not_majority_timeout"])
        chk(f"{lg}.majority_agree", sum(1 for t in mine if t["result"] == "MAJORITY_AGREE"), P["majority_agree"])
        chk(f"{lg}.first_round_consensus", sum(1 for t in mine if t["result"] == "MAJORITY_AGREE" and t["nrounds"] == 1),
            P["first_round_consensus"])
        chk(f"{lg}.tx_with_r1_dissent", sum(1 for t in mine if t["r1_dis"]), P["tx_with_r1_dissent"])
        chk(f"{lg}.dissent_votes_total", sum(t["dis"] for t in mine), P["dissent_votes_total"])
        m = median([t["lat"] for t in mine])
        chk(f"{lg}.median_t_decided_s", round(m, 2) if m is not None else None, P["median_t_decided_s"], tol=0.011)  # analyze rounds before the median
        if lg != "en":
            fl = sum(1 for c in clear if (c, lg) in main_ and (c, "en") in main_
                     and main_[(c, lg)]["final"] != main_[(c, "en")]["final"])
            chk(f"{lg}.flips_vs_en_clear", fl, P["flips_vs_en_clear"])
            fa = sum(1 for c in cases if (c, lg) in main_ and (c, "en") in main_
                     and main_[(c, lg)]["final"] != main_[(c, "en")]["final"])
            chk(f"{lg}.flips_vs_en_all", fa, P["flips_vs_en_all"])
    Q = S["pooled"]
    en_k = sum(1 for c in clear if (c, "en") in main_ and main_[(c, "en")]["final"] == cases[c]["expected"])
    non = [(c, l) for c in clear for l in LANGS[1:] if (c, l) in main_]
    non_k = sum(1 for c, l in non if main_[(c, l)]["final"] == cases[c]["expected"])
    chk("pooled.non_en_clear_correct", non_k, Q["non_en_clear_correct"])
    chk("pooled.non_en_clear_n", len(non), Q["non_en_clear_n"])
    chk("pooled.fisher_p_en_vs_non_en_clear", round(fisher(en_k, len(clear) - en_k, non_k, len(non) - non_k), 4),
        Q["fisher_p_en_vs_non_en_clear"], tol=1e-4)
    chk("pooled.flips_vs_en_clear_total", sum(1 for c, l in non if main_[(c, l)]["final"] != main_[(c, "en")]["final"]),
        Q["flips_vs_en_clear_total"])
    chk("pooled.dissent_votes_clear_main", sum(t["dis"] for (c, l), t in main_.items() if cases[c]["expected"]),
        Q["dissent_votes_clear_main"])
    chk("pooled.dissent_votes_borderline_main", sum(t["dis"] for (c, l), t in main_.items() if not cases[c]["expected"]),
        Q["dissent_votes_borderline_main"])
    chk("pooled.all_main_majority_agree", sum(1 for t in main_.values() if t["result"] == "MAJORITY_AGREE"),
        Q["all_main_majority_agree"])
    chk("pooled.all_clear_correct", sum(1 for (c, l), t in main_.items() if cases[c]["expected"]
                                        and t["final"] == cases[c]["expected"]), Q["all_clear_correct"])
    en_dis = sum(1 for (c, l), t in main_.items() if l == "en" and t["r1_dis"])
    nd = sum(1 for (c, l), t in main_.items() if l != "en" and t["r1_dis"])
    ntx = sum(1 for (c, l) in main_ if l != "en")
    entx = sum(1 for (c, l) in main_ if l == "en")
    chk("pooled.fisher_p_r1_dissent_en_vs_non_en", round(fisher(en_dis, entx - en_dis, nd, ntx - nd), 4),
        Q["fisher_p_r1_dissent_en_vs_non_en"], tol=1e-4)
    B = S["borderline"]
    border = [c for c in cases if not cases[c]["expected"]]
    nat = [t for t in txs if t["case"] in border and t["mode"] == "native" and t["phase"] in ("main", "repeat")]
    chk("borderline.native_runs", len(nat), B["native_runs"])
    def mode_of(xs):
        if not xs:
            return None
        cnt = {}
        for x in xs:
            cnt[x] = cnt.get(x, 0) + 1
        best = sorted(cnt.items(), key=lambda kv: -kv[1])
        return "TIE" if len(best) > 1 and best[0][1] == best[1][1] else best[0][0]
    for c in border:
        PC = B["per_case"][c]
        en_o = [t["final"] for t in nat if t["case"] == c and t["lang"] == "en"]
        ne_o = [t["final"] for t in nat if t["case"] == c and t["lang"] != "en"]
        m = mode_of(ne_o)
        chk(f"borderline.{c}.en_modal", mode_of(en_o), PC["en_modal"])
        chk(f"borderline.{c}.non_en_modal", m, PC["non_en_modal"])
        chk(f"borderline.{c}.en_runs", len(en_o), PC["en_runs"])
        chk(f"borderline.{c}.non_en_matching_non_en_modal", sum(1 for o in ne_o if o == m), PC["non_en_matching_non_en_modal"])
        chk(f"borderline.{c}.en_matching_non_en_modal", sum(1 for o in en_o if o == m), PC["en_matching_non_en_modal"])
        ev, nv = sum(o != "NO_VERDICT" for o in en_o), sum(o != "NO_VERDICT" for o in ne_o)
        chk(f"borderline.{c}.fisher_p_verdict_reached", round(fisher(ev, len(en_o) - ev, nv, len(ne_o) - nv), 4),
            PC["fisher_p_verdict_reached_en_vs_non_en"], tol=1e-4)
        em, nm = sum(o == m for o in en_o), sum(o == m for o in ne_o)
        chk(f"borderline.{c}.fisher_p_modal", round(fisher(em, len(en_o) - em, nm, len(ne_o) - nm), 4),
            PC["fisher_p_modal_en_vs_non_en"], tol=1e-4)
    tr = [t for t in txs if t["mode"] == "translate"]
    chk("borderline.translate_runs", len(tr), B["translate_runs"])
    same_lang_mode = {(c, l): mode_of([t["final"] for t in nat if t["case"] == c and t["lang"] == l])
                      for c in border for l in LANGS}
    chk("borderline.translate_matching_native_modal_same_lang",
        sum(1 for t in tr if t["final"] == same_lang_mode[(t["case"], t["lang"])]),
        B["translate_matching_native_modal_same_lang"])
    chk("transactions_analysed", len(txs), S["transactions_analysed"])
    n_fail = sum(1 for c in checks if c["status"] == "FAIL")
    out = {"overall": "PASS" if n_fail == 0 else "FAIL", "checks_total": len(checks), "checks_failed": n_fail,
           "checks": checks}
    json.dump(out, open(os.path.join(D, "verify.json"), "w"), indent=1, ensure_ascii=False)
    print(out["overall"], f"{len(checks) - n_fail}/{len(checks)} checks")
    for c in checks:
        if c["status"] == "FAIL":
            print("  FAIL", c)
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
