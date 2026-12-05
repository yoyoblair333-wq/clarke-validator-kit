"""Run the pre-registered analysis (data/prereg.json) and write data/summary.json + data/weather.json.

    python -m glweather analyze
"""
import json
import math
import os
from collections import Counter, defaultdict

import numpy as np

from . import detect as D
from . import ingest as I
from . import incidents as INC
from .stats import mantel_haenszel, sig, wilson

SUMMARY = os.path.join(I.DATA, "summary.json")
WEATHER = os.path.join(I.DATA, "weather.json")
ATLAS_SUMMARY = os.path.join(I.ATLAS, "summary.json")
MATCH_MIN = 15 * 60
FAMILY_MAKER = {"gpt-6.1-sol": "OpenAI", "gpt-oss-120b": "OpenAI", "claude-sonnet-5.5": "Anthropic",
                "gemini-3.5-flash-lite": "Google", "gemma-4-31b": "Google", "grok-4.3": "xAI",
                "mistral-large-2512": "Mistral", "deepseek-v4.1-flash-1017": "DeepSeek", "kimi-k2.7-code": "Moonshot",
                "glm-5.3": "Zhipu", "minimax-m3": "MiniMax", "qwen3.8-27b": "Alibaba"}


def strata(rows, exposed, event):
    t = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        t[r["rid"]][(0 if exposed(r) else 2) + (0 if event(r) else 1)] += 1
    return [tuple(v) for v in t.values()]


def or_block(rows, exposed, event):
    m = mantel_haenszel(strata(rows, exposed, event))
    (ea, en), (ua, un) = m["exposed"], m["unexposed"]
    return {"or": sig(m["or"]), "ci95": [sig(m["ci95"][0], 4), sig(m["ci95"][1], 4)], "p": sig(m["p"], 4),
            "strata": m["strata"], "exposed": [ea, en], "unexposed": [ua, un],
            "exposed_rate": sig(ea / en, 4) if en else None, "unexposed_rate": sig(ua / un, 4) if un else None}


def c3(seats):
    atlas = json.load(open(ATLAS_SUMMARY))
    router = or_block([s for s in seats if s["gateway"]], lambda r: r["gateway"] == "llm-router", lambda r: r["vote"] == "idle")
    sonnet = or_block([s for s in seats if s["family"]], lambda r: r["family"] == "claude-sonnet-5.5", lambda r: r["vote"] == "timeout")
    out = {}
    for key, mine, ref in (("router_cancelled", router, atlas["router_cancelled"]),
                           ("claude_sonnet_timeouts", sonnet, atlas["claude_sonnet_timeouts"])):
        same_margins = mine["exposed"] == ref["exposed"] and mine["unexposed"] == ref["rest"]
        same_or = sig(mine["or"]) == sig(ref["or_all"])
        out[key] = {"glweather": mine, "atlas_summary": {"or_all": ref["or_all"], "exposed": ref["exposed"], "rest": ref["rest"]},
                    "margins_identical": same_margins, "or_identical_6sig": same_or, "exact": bool(same_margins and same_or)}
    out["pass"] = all(out[k]["exact"] for k in ("router_cancelled", "claude_sonnet_timeouts"))
    return out


def stream_summary(st, cal, label):
    O = st.counts()
    f, S, fc, fs, windows = D.flags(O, st.E, cal["h_cusum"], cal["h_scan"])
    eps = D.episodes(f)
    return O, f, S, windows, eps


def analyze(n_cal=500, n_far=500, n_secondary=200):
    seats = I.impute_labels(I.atlas_seats())
    res = {"study": "tools/glweather", "prereg": "data/prereg.json", "seats": len(seats),
           "seats_untimed": sum(1 for s in seats if s["t"] is None)}
    res["C3"] = c3(seats)

    # ---------------------------------------------------------------- cluster rounds
    to_by_round = Counter(s["rid"] for s in seats if s["vote"] == "timeout")
    clusters = sorted(r for r, k in to_by_round.items() if k >= 2)
    rtime = {}
    for s in seats:
        rtime.setdefault(s["rid"], s["t"])
    st = D.Stream(seats, lambda s: s["vote"] == "timeout")
    t0 = st.t0
    cbin = {r: (int((rtime[r] - t0) // D.BIN) if rtime.get(r) is not None else None) for r in clusters}

    # ---------------------------------------------------------------- C1
    cal = D.calibrate(st, n_perm=n_cal, seed=101)
    O, f, S, windows, eps = stream_summary(st, cal, "timeout")
    detected = [r for r in clusters if cbin[r] is not None and f[cbin[r]]]
    far = D.false_alarm(st, cal["h_cusum"], cal["h_scan"], n_perm=n_far, seed=202, cluster_bins=[cbin[r] for r in clusters])
    null_hits = far.pop("cluster_bins_flagged_null")
    k, n = len(detected), len(clusters)
    c1 = {"cluster_rounds": n, "cluster_rounds_untimed": sum(1 for r in clusters if cbin[r] is None),
          "detected": k, "detected_share": round(k / n, 4) if n else None, "detected_wilson95": [round(x, 4) for x in wilson(k, n)],
          "missed": [{"rid": r, "time": INC.iso(rtime[r]) if rtime.get(r) else None, "timeouts": to_by_round[r]} for r in clusters if r not in detected],
          "calibration": cal, "false_alarm": far,
          "false_alarm_wilson95": [round(x, 4) for x in wilson(far["replicates_with_any_alarm"], far["n_perm"])],
          "null_cluster_rounds_flagged": {"mean": round(float(np.mean(null_hits)), 3), "p95": float(np.quantile(null_hits, 0.95)),
                                          "max": int(max(null_hits)), "share_reaching_observed": round(sum(1 for x in null_hits if x >= k) / len(null_hits), 4)},
          "flagged_bins": int(f.sum()), "bins": st.nb}
    c1["pass"] = bool(n and k / n >= 0.8 and far["false_alarm_share"] <= 0.05)
    res["C1"] = c1

    # ---------------------------------------------------------------- episodes (detected clusters)
    ep_rows = []
    for a, b in eps:
        start, end = t0 + a * D.BIN, t0 + (b + 1) * D.BIN
        in_ep = [s for s in st.rows if a <= int((s["t"] - t0) // D.BIN) <= b]
        tos = [s for s in in_ep if s["vote"] == "timeout"]
        ep_rows.append({"start": INC.iso(start), "end": INC.iso(end), "start_ts": start, "end_ts": end, "bins": b - a + 1,
                        "observed": int(O[a:b + 1].sum()), "expected": round(float(st.E[a:b + 1].sum()), 3),
                        "seats": len(in_ep), "cluster_rounds": sum(1 for r in clusters if cbin[r] is not None and a <= cbin[r] <= b),
                        "timeouts_by_family": dict(Counter(s["family_i"] or "?" for s in tos).most_common()),
                        "timeouts_by_gateway": dict(Counter(s["gateway_i"] or "?" for s in tos).most_common()),
                        "timeouts_by_validator": dict(Counter(s["address"][:10] for s in tos).most_common())})
    res["episodes"] = ep_rows

    # ---------------------------------------------------------------- C2: incident correlator
    incs, cov = INC.load_incidents()
    matched = []
    for e in ep_rows:
        hits, hits_maker = [], []
        makers = {FAMILY_MAKER.get(fm) for fm in e["timeouts_by_family"]}
        if "openrouter" in e["timeouts_by_gateway"]:
            makers.add("OpenRouter (gateway)")
        for i in incs:
            if i["start_ts"] is None:
                continue
            lo, hi = i["start_ts"] - MATCH_MIN, (i["end_ts"] or i["start_ts"]) + MATCH_MIN
            if e["start_ts"] <= hi and e["end_ts"] >= lo:
                hits.append(i["provider"] + ": " + i["name"])
                if i["maker"] in makers:
                    hits_maker.append(i["provider"] + ": " + i["name"])
        e["incidents_within_15min"] = hits
        e["matched_maker_incidents_within_15min"] = hits_maker
        matched.append((bool(hits), bool(hits_maker)))
    ne = len(ep_rows)
    ka = sum(1 for a, _ in matched if a)
    km = sum(1 for _, b in matched if b)
    window = (min(s["t"] for s in seats), max(s["t"] for s in seats))
    in_window = [i for i in incs if i["start_ts"] and i["start_ts"] - MATCH_MIN <= window[1] and (i["end_ts"] or i["start_ts"]) + MATCH_MIN >= window[0]]
    c2 = {"detected_clusters": ne, "within_15min_any_provider": ka, "share_any": round(ka / ne, 4) if ne else None,
          "share_any_wilson95": [round(x, 4) for x in wilson(ka, ne)] if ne else None,
          "within_15min_matched_maker": km, "share_matched": round(km / ne, 4) if ne else None,
          "incidents_read": len(incs), "incidents_in_study_window": [{k: i[k] for k in ("provider", "name", "start", "end", "seen_by")} for i in in_window],
          "coverage": cov, "study_window": [INC.iso(window[0]), INC.iso(window[1])]}
    c2["attribution"] = ("GenLayer side (router / gateway / node): fewer than 25% of detected clusters sit within 15 minutes of any "
                         "published provider incident on the pages that could be read" if ne and ka / ne < 0.25 else
                         "provider side: at least 25% of detected clusters sit within 15 minutes of a published incident")
    c2["share_lt_25pct"] = bool(ne and ka / ne < 0.25)
    res["C2"] = c2

    # ---------------------------------------------------------------- controls: quiet-period baseline
    unf = ~f
    q2 = np.arange(st.nb) < 8   # first two hours (8 bins) of the day, fixed before looking
    res["controls"] = {
        "quiet_unflagged_bins": {"observed": int(O[unf].sum()), "expected": round(float(st.E[unf].sum()), 3),
                                 "ratio": round(float(O[unf].sum() / st.E[unf].sum()), 3) if st.E[unf].sum() else None, "bins": int(unf.sum())},
        "flagged_bins": {"observed": int(O[f].sum()), "expected": round(float(st.E[f].sum()), 3),
                         "ratio": round(float(O[f].sum() / st.E[f].sum()), 3) if st.E[f].sum() else None, "bins": int(f.sum())},
        "first_two_hours": {"observed": int(O[q2].sum()), "expected": round(float(st.E[q2].sum()), 3),
                            "ratio": round(float(O[q2].sum() / st.E[q2].sum()), 3) if st.E[q2].sum() else None},
    }

    # ---------------------------------------------------------------- where the cluster timeouts come from
    cl = set(clusters)
    cts = [s for s in seats if s["rid"] in cl and s["vote"] == "timeout"]
    res["cluster_timeouts"] = {"seats": len(cts), "by_family": dict(Counter(s["family_i"] or "?" for s in cts).most_common()),
                               "by_gateway": dict(Counter(s["gateway_i"] or "?" for s in cts).most_common()),
                               "rounds": [{"rid": r[:14] + "…" + r[-4:], "time": INC.iso(rtime[r]) if rtime.get(r) else None,
                                           "timeouts": to_by_round[r], "detected": r in detected} for r in clusters]}
    allto = [s for s in seats if s["vote"] == "timeout"]
    res["timeouts_by_family_gateway"] = dict(Counter("%s via %s" % (s["family_i"] or "?", s["gateway_i"] or "?") for s in allto).most_common())
    # per validator, per half of the day (data cover 02:00-05:15 and 18:30-21:10 UTC only)
    pv = defaultdict(lambda: {"family": "", "gateway": "", "morning": [0, 0], "evening": [0, 0]})
    for s in seats:
        r = pv[s["address"]]
        r["family"], r["gateway"] = s["family_i"], s["gateway_i"]
        half = "morning" if (s["t"] - t0) < 12 * 3600 else "evening"
        r[half][1] += 1
        r[half][0] += s["vote"] == "timeout"
    res["timeouts_by_validator_half"] = {a: v for a, v in sorted(pv.items(), key=lambda kv: -(kv[1]["morning"][0] + kv[1]["evening"][0]))}
    # gateway split within one family, same round: does claude-sonnet-5.5 time out on both gateways?
    cs = [s for s in seats if s["family_i"] == "claude-sonnet-5.5"]
    res["claude_sonnet_by_gateway"] = {g: {"timeouts": sum(1 for s in cs if s["gateway_i"] == g and s["vote"] == "timeout"),
                                           "seats": sum(1 for s in cs if s["gateway_i"] == g)} for g in ("llm-router", "openrouter")}
    res["claude_sonnet_router_vs_openrouter_same_round"] = or_block(cs, lambda r: r["gateway_i"] == "llm-router", lambda r: r["vote"] == "timeout")
    res["timeline_coverage"] = [[INC.iso(t0 + a * D.BIN), INC.iso(t0 + (b + 1) * D.BIN)] for a, b in D.episodes(st.n_seats > 0)]

    # ---------------------------------------------------------------- secondary weather streams (descriptive)
    weather = {"t0": t0, "bin_seconds": D.BIN, "bins": st.nb, "primary": {
        "observed": O.tolist(), "expected": [round(x, 4) for x in st.E.tolist()], "cusum": [round(x, 3) for x in S.tolist()],
        "flag": f.astype(int).tolist(), "seats": st.n_seats.tolist(), "h_cusum": cal["h_cusum"], "h_scan": cal["h_scan"],
        "cluster_bins": [cbin[r] for r in clusters if cbin[r] is not None]}, "streams": []}
    groups = [("family_i", fm) for fm in sorted({s["family_i"] for s in seats if s["family_i"]})] + \
             [("gateway_i", g) for g in ("llm-router", "openrouter")]
    for kind, val in groups:
        for ev in ("timeout", "idle", "disagree"):
            rows = [s for s in seats if s[kind] == val]
            if ev == "disagree":
                rows = [s for s in rows if s["vote"] in ("agree", "disagree")]
            if not rows:
                continue
            ss = D.Stream(rows, lambda s, ev=ev: s["vote"] == ev, t0=t0, t1=t0 + st.nb * D.BIN - 1)
            Os = ss.counts()
            if Os.sum() == 0:
                cals = {"h_cusum": math.inf, "h_scan": math.inf}
                fl = np.zeros(ss.nb, dtype=bool)
            else:
                cals = D.calibrate(ss, n_perm=n_secondary, seed=101)
                fl = D.flags(Os, ss.E, cals["h_cusum"], cals["h_scan"])[0]
            weather["streams"].append({"kind": kind.replace("_i", ""), "value": val, "event": ev, "seats": len(ss.rows),
                                       "events": int(Os.sum()), "rate": round(float(Os.sum() / max(len(ss.rows), 1)), 4),
                                       "observed": Os.astype(int).tolist(), "n": ss.n_seats.tolist(),
                                       "expected": [round(x, 4) for x in ss.E.tolist()], "flag": fl.astype(int).tolist(),
                                       "flagged_bins": int(fl.sum())})
    res["secondary_streams_flagged"] = {"%s=%s %s" % (w["kind"], w["value"], w["event"]): w["flagged_bins"]
                                        for w in weather["streams"] if w["flagged_bins"]}
    res["label_imputation"] = {"seats_family_filled": sum(1 for s in seats if not s["family"] and s["family_i"]),
                               "seats_gateway_filled": sum(1 for s in seats if not s["gateway"] and s["gateway_i"]),
                               "rule": "validator's own configured family and gateway (one per address all day); used for the weather panels, never for C3"}
    res["incidents"] = [{k: i[k] for k in ("provider", "maker", "name", "start", "end", "seen_by")} for i in incs]
    weather["incidents"] = res["incidents"]
    weather["episodes"] = [{k: e[k] for k in ("start", "end", "observed", "expected", "cluster_rounds", "timeouts_by_family",
                                              "timeouts_by_gateway", "incidents_within_15min")} for e in ep_rows]
    json.dump(clean(res), open(SUMMARY, "w"), indent=1, sort_keys=True)
    json.dump(clean(weather), open(WEATHER, "w"), separators=(",", ":"), sort_keys=True)
    return res


def clean(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return clean(float(x))
    if isinstance(x, np.bool_):
        return bool(x)
    return x


if __name__ == "__main__":
    r = analyze()
    print(json.dumps({k: r[k] for k in ("C1", "C2", "C3")}, indent=1, default=str)[:4000])
