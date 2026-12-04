"""Public stage: turn the private scan, the receipts and the live probe into the anonymous tables in ../data.

    python -m webdeps.analysis

Nothing written here names a contract, a wallet or a tenant host. Domains are published by name only
when contracts from at least three different deployers reach them, or when they belong to a known public
operator (domains.OPERATORS); everything else is counted under "other".
"""
import base64
import csv
import gzip
import json
import math
import os
import re
from collections import Counter, defaultdict

from .domains import registrable, is_real, operator, host_label
from .observe import trouble
from .pipeline import RAW, iter_txs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
STATIC_KINDS = ("literal", "template", "wildcard")
MIN_DEPLOYERS = 3      # a domain without a known public operator is named only if 3+ deployers' contracts reach it
DYN_KINDS = ("dynamic_arg", "dynamic_state", "dynamic_other")


# ----------------------------------------------------------------------------- helpers
def pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def wilson(k, n, z=1.96):
    """95% Wilson interval for k of n, in percent."""
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(100 * max(0, c - h), 1), round(100 * min(1, c + h), 1))


def spearman(xs, ys):
    """Spearman rank correlation and a two-sided permutation p-value (exact enough for n <= 40)."""
    import random

    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r

    def corr(a, b):
        n = len(a)
        ma, mb = sum(a) / n, sum(b) / n
        sa = math.sqrt(sum((x - ma) ** 2 for x in a))
        sb = math.sqrt(sum((x - mb) ** 2 for x in b))
        return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else 0.0

    rx, ry = ranks(xs), ranks(ys)
    rho = corr(rx, ry)
    rng = random.Random(20261204)
    ge = 0
    N = 20000
    for _ in range(N):
        p = ry[:]
        rng.shuffle(p)
        if abs(corr(rx, p)) >= abs(rho) - 1e-12:
            ge += 1
    return round(rho, 3), round((ge + 1) / (N + 1), 4)


def provider_from(obs):
    """CDN / edge provider from response headers (observed), or None."""
    hv, hp = obs.get("hv") or {}, set(obs.get("hp") or [])
    server = (hv.get("server") or "").lower()
    if "cf-ray" in hp or server.startswith("cloudflare"):
        return "Cloudflare"
    if "x-amz-cf-id" in hp or "cloudfront" in server or hv.get("x-amz-cf-pop"):
        return "Amazon CloudFront"
    if "x-fastly-request-id" in hp or "x-timer" in hp and "varnish" in (hv.get("via") or "").lower() \
            or "cache-" in (hv.get("x-served-by") or ""):
        return "Fastly"
    if "akamai-grn" in hp or "x-akamai-transformed" in hp or "akamai" in server:
        return "Akamai"
    if "x-vercel-id" in hp or server == "vercel":
        return "Vercel"
    if "x-nf-request-id" in hp or server == "netlify":
        return "Netlify"
    if "google frontend" in server or "gws" == server or "x-goog-generation" in hp or "x-guploader-uploadid" in hp:
        return "Google Cloud"
    if "x-github-request-id" in hp or server == "github.com":
        return "GitHub (own network)"
    if "x-azure-ref" in hp:
        return "Microsoft Azure Front Door"
    if server.startswith("mw") or "wikimedia" in (hv.get("via") or "").lower() or re.search(r"\bcp\d{4}", hv.get("x-cache") or ""):
        return "Wikimedia (own CDN)"
    return "origin server, no CDN seen"


SKIP_PROVIDER = ("origin server, no CDN seen", "not seen (render only)")


# ----------------------------------------------------------------------------- loading
def load():
    scans = json.load(open(os.path.join(RAW, "scan.json")))["sources"]
    contracts = json.load(open(os.path.join(RAW, "contracts_full.json")))
    with gzip.open(os.path.join(RAW, "observed.jsonl.gz"), "rt") as f:
        obs = [json.loads(line) for line in f]
    return scans, contracts, obs


def source_hosts(sc):
    """(static hosts, dynamic kinds) of one scanned source."""
    hs, dyn = set(), set()
    for s in sc.get("sites") or []:
        for k, v in s["kinds"].items():
            if k in STATIC_KINDS:
                hs |= set(v)
            elif k in DYN_KINDS:
                dyn.add(k)
    return {h for h in hs if is_real(registrable(h))}, dyn


# ----------------------------------------------------------------------------- static map
def static_map(scans, contracts):
    parsed = {k: v for k, v in scans.items() if "parse_error" not in v}
    web = {k: v for k, v in parsed.items() if v.get("sites")}
    S = {"sources_total": len(scans), "sources_parsed": len(parsed), "sources_with_web": len(web)}
    # sites by api, wrapper and URL kind
    api, wr, kinds, kinds_site = Counter(), Counter(), Counter(), Counter()
    site_n = 0
    resolved_sources = 0
    dyn_only_sources = 0
    literal_fallback = 0
    for k, v in web.items():
        hs, dyn = source_hosts(v)
        resolved_sources += bool(hs)
        if not hs:
            dyn_only_sources += 1
            if any(is_real(registrable(h)) for h in v.get("module_url_hosts", [])):
                literal_fallback += 1
        for s in v["sites"]:
            site_n += 1
            api[s["api"] if s["api"] != "request" else "request:" + str(s.get("verb"))] += 1
            for w in s["wrappers"]:
                wr[w] += 1
            ks = set(s["kinds"]) - {"not_a_url"}
            for kk in ks:
                kinds[kk] += 1
            best = next((x for x in ("literal", "template", "wildcard", "dynamic_arg", "dynamic_state", "dynamic_other")
                         if x in ks), "unresolved")
            kinds_site[best] += 1
    S.update({"web_call_sites": site_n, "sites_by_api": dict(api), "sites_by_wrapper": dict(wr),
              "site_kind_any": dict(kinds), "site_kind_best": dict(kinds_site),
              "sources_with_a_static_host": resolved_sources, "sources_only_runtime_urls": dyn_only_sources,
              "sources_only_runtime_urls_but_url_literals_in_module": literal_fallback,
              "llm_sources": sum(1 for v in parsed.values() if v.get("llm_calls")),
              "web_and_llm_sources": sum(1 for v in web.values() if v.get("llm_calls"))})
    # deployed contracts
    web_contracts = {}
    for a, c in contracts.items():
        codes = [x for x in c["codes"] if x in web]
        if not codes:
            continue
        hs, dyn = set(), set()
        for x in codes:
            h, d = source_hosts(web[x])
            hs |= h
            dyn |= d
        arg_hosts = {h for h in c.get("arg_hosts", []) if is_real(registrable(h))} if dyn else set()
        web_contracts[a] = {"static": hs, "args": arg_hosts - hs, "dyn": dyn, "deployer": c.get("deployer"),
                            "codes": codes}
    S["contracts_known"] = sum(1 for c in contracts.values() if c["codes"])
    S["contracts_with_web"] = len(web_contracts)
    S["contracts_static_host"] = sum(1 for c in web_contracts.values() if c["static"])
    S["contracts_runtime_only"] = sum(1 for c in web_contracts.values() if not c["static"])
    S["contracts_runtime_only_with_arg_hosts"] = sum(1 for c in web_contracts.values() if not c["static"] and c["args"])
    S["contracts_any_dynamic_site"] = sum(1 for c in web_contracts.values() if c["dyn"])
    return S, web, web_contracts


# ----------------------------------------------------------------------------- probe
def load_probe():
    p = os.path.join(DATA, "probe_run.json")
    if not os.path.exists(p):
        return None
    from genlayer_py.abi import calldata
    d = json.load(open(p))
    rounds = defaultdict(dict)       # host -> round -> {"as_used": obs, "headers": obs}
    agree = {}
    seconds = {}
    for s in d["steps"]:
        rec = s.get("receipt") or {}
        rr = rec.get("rounds") or []
        if s["name"].startswith("observe_") and rr:
            eq = rr[0]["leader"].get("eq") or {}
            vals = list(eq.values()) if isinstance(eq, dict) else eq
            if not vals:
                continue
            b = base64.b64decode(vals[0])
            if b[:1] != b"\x00":
                continue
            out = json.loads(calldata.decode(b[1:]))
            for it, o in zip(s["items"], out):
                rounds[it["host"]].setdefault(s["round"], {})[it["role"]] = o
        elif s["name"].startswith("agree_") and s.get("host"):
            agree[(s["host"], s["level"])] = {
                "result": rec.get("result_name"), "status": rec.get("status"), "rounds": len(rr),
                "votes": [[v["vote"] for v in r["validators"]] for r in rr],
                "flagged": [[bool(v.get("nondet_disagree")) for v in r["validators"]] for r in rr],
                "leader_s": [r["leader"].get("s") for r in rr],
                "validator_s": [[v.get("s") for v in r["validators"] if v.get("vote") not in ("idle", None)] for r in rr],
            }
            if s["level"] == "raw" and rr and rr[0]["leader"].get("s") is not None:
                seconds[s["host"]] = rr[0]["leader"]["s"] / 1000.0      # Studio reports milliseconds
    return {"run": d, "rounds": rounds, "agree": agree, "seconds": seconds}


def probe_table(P, targets):
    rows = []
    for host, spec, why in targets:
        r = P["rounds"].get(host, {})
        seq = [r.get(x, {}).get("as_used") for x in ("A", "B", "C")]
        seq = [o for o in seq if o is not None]
        hdr = [r.get(x, {}).get("headers") or r.get(x, {}).get("as_used") for x in ("A", "B", "C")]
        hdr = [o for o in hdr if o is not None and (o.get("hv") or o.get("hp"))]
        ok = [o for o in seq if not o.get("err") and o.get("st") and 200 <= o["st"] < 300]
        statuses = [o.get("st") if not o.get("err") or o.get("st") else "error" for o in seq]

        def changed(level):
            vals = [o.get(level) for o in ok]
            if len(vals) < 2:
                return None
            return sum(1 for a, b in zip(vals, vals[1:]) if a != b)
        # a bot-wall marker counts only on a refused or tiny page (a full page can mention "captcha" in passing)
        bot = sorted({m for o in seq + hdr for m in (o.get("bot") or [])
                      if (o.get("st") or 0) >= 400 or (o.get("n") or 0) < 20000})
        err = next((o.get("err") for o in seq if o.get("err")), "")
        cause = re.search(r"'causes': \['([A-Z_]+)'", err or "")
        prov = Counter(provider_from(o) for o in hdr)
        ag = P["agree"].get((host, "raw"))
        agm = P["agree"].get((host, "mask"))
        rows.append({
            "host": host, "used_for": why, "fetched_as": spec["m"], "probes": len(seq),
            "statuses": "/".join(str(x) for x in statuses), "ok_rounds": len(ok),
            "error_cause": cause.group(1) if cause else ("" if not err else "other"),
            "body_bytes": max((o.get("n") or 0) for o in seq) if seq else None,
            "format": ok[0].get("fmt") if ok else "", "bot_wall_markers": ";".join(bot),
            "raw_changes": changed("raw"), "canon_changes": changed("canon"), "mask_changes": changed("mask"),
            "provider": prov.most_common(1)[0][0] if prov else "not seen (render only)",
            "leader_fetch_s": round(P["seconds"][host], 1) if P["seconds"].get(host) is not None else None,
            "agree_raw": _agree_label(ag), "agree_raw_rounds": ag["rounds"] if ag else None,
            "agree_mask": _agree_label(agm),
        })
    return rows


def _agree_label(a):
    if not a:
        return ""
    first = [v for v in a["votes"][0] if v not in ("idle", None)] if a["votes"] else []
    dis = sum(1 for v in first if v != "agree")
    tag = "unanimous" if not dis else f"{dis} of {len(first)} disagreed"
    if a["rounds"] > 1:
        tag += f"; {a['rounds']} rounds"
    return f"{a['result']} ({tag})"


# ----------------------------------------------------------------------------- main
def main():
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from targets import TARGETS

    os.makedirs(DATA, exist_ok=True)
    scans, contracts, obs = load()
    S, web, wc = static_map(scans, contracts)

    # ---- observed transactions
    ran = [o for o in obs if o["ran_nondet"]]
    S["obs_web_reaching_txs"] = len(obs)
    S["obs_txs_ran_nondet"] = len(ran)
    S["obs_txs_with_host"] = sum(1 for o in ran if o["hosts"])
    S["obs_contracts"] = len({o["to"] for o in ran})
    fails = Counter(o["fail"] for o in ran)
    S["obs_fail_kinds"] = dict(fails)
    S["obs_trouble"] = sum(1 for o in ran if trouble(o))
    S["obs_disagree_tx"] = sum(1 for o in ran if o["v_disagree"] > 0)
    S["obs_flagged_disagree_tx"] = sum(1 for o in ran if o["v_flagged"] > 0)
    S["obs_rotated_tx"] = sum(1 for o in ran if o["rounds"] > 1)
    S["obs_timeout_tx"] = sum(1 for o in ran if o["v_timeout"] > 0)
    S["obs_error_statuses"] = dict(Counter(str(o["status"]) for o in ran if o["fail"] in ("web", "soft") and o["status"]))
    S["obs_error_causes"] = dict(Counter(o["cause"] for o in ran if o["cause"]))

    # baseline: transactions that ran non-deterministic blocks but whose method reaches no web call
    web_hashes = {o["hash"] for o in obs}
    base = Counter()
    for t in iter_txs():
        if t.get("type") not in (1, 2) or t.get("triggered_by") or not t.get("eq") or t["hash"] in web_hashes:
            continue
        sc = scans.get(t.get("code_sha") or (contracts.get((t.get("to") or "").lower()) or {}).get("code"))
        if not sc or "parse_error" in sc:
            continue
        v = [x[0] for x in t.get("validators") or []]
        r = {"v_disagree": v.count("disagree"), "v_timeout": v.count("timeout"), "rounds": t.get("rounds") or 0}
        kind = "llm_only" if not sc.get("sites") else "web_contract_other_method"
        base[kind + "_n"] += 1
        base[kind + "_trouble"] += trouble(r)
        base[kind + "_disagree"] += r["v_disagree"] > 0
        base[kind + "_rotated"] += r["rounds"] > 1
    S["baseline"] = dict(base)

    # consensus trouble by how the web read is judged and fetched
    by = defaultdict(Counter)
    for o in ran:
        w = o["wrappers"]
        wk = w[0] if len(w) == 1 else ("mixed" if w else "none_found")
        by["wrapper:" + wk]["n"] += 1
        by["wrapper:" + wk]["t"] += trouble(o)
        ak = "render" if o["apis"] == ["render"] else ("get" if set(o["apis"]) <= {"get", "request", "post", "head"} else "mixed")
        by["api:" + ak]["n"] += 1
        by["api:" + ak]["t"] += trouble(o)
        hk = "static" if o["static_hosts"] else ("args" if o["arg_hosts"] else "unknown")
        by["host_source:" + hk]["n"] += 1
        by["host_source:" + hk]["t"] += trouble(o)
        llm = bool((scans.get(o["code"]) or {}).get("llm_calls"))
        lk = "web_and_llm" if llm else "web_only"
        by["source:" + lk]["n"] += 1
        by["source:" + lk]["t"] += trouble(o)
        if not llm:
            by["web_only_wrapper:" + wk]["n"] += 1
            by["web_only_wrapper:" + wk]["t"] += trouble(o)
            by["web_only_api:" + ak]["n"] += 1
            by["web_only_api:" + ak]["t"] += trouble(o)
            by["web_only_host_source:" + hk]["n"] += 1
            by["web_only_host_source:" + hk]["t"] += trouble(o)
    # "no AI anywhere": no LLM call in the source and the web read judged by strict_eq or a coded validator
    pure = [o for o in ran if not (scans.get(o["code"]) or {}).get("llm_calls")
            and set(o["wrappers"]) <= {"strict_eq", "custom_validator"}]
    for o in pure:
        ak = "render" if o["apis"] == ["render"] else ("get" if set(o["apis"]) <= {"get", "request", "post", "head"} else "mixed")
        by["no_ai:all"]["n"] += 1
        by["no_ai:all"]["t"] += trouble(o)
        by["no_ai_api:" + ak]["n"] += 1
        by["no_ai_api:" + ak]["t"] += trouble(o)
        for w in o["wrappers"]:
            by["no_ai_wrapper:" + w]["n"] += 1
            by["no_ai_wrapper:" + w]["t"] += trouble(o)
    S["trouble_by"] = {k: {"n": v["n"], "trouble": v["t"], "pct": pct(v["t"], v["n"]), "ci95": wilson(v["t"], v["n"])}
                       for k, v in sorted(by.items())}

    # ---- per-domain aggregates (registrable domain level)
    dom = defaultdict(lambda: {"hosts": set(), "sources": set(), "contracts": set(), "contracts_static": set(),
                               "deployers": set(), "txs": 0, "tx_contracts": set(), "web_fail": 0, "soft_fail": 0,
                               "trouble": 0, "disagree": 0, "rotated": 0, "apis": Counter(), "wrappers": Counter(),
                               "kinds": Counter()})
    for k, v in web.items():
        for s in v["sites"]:
            for kk, hs in s["kinds"].items():
                if kk not in STATIC_KINDS:
                    continue
                for h in hs:
                    d = registrable(h)
                    if not is_real(d):
                        continue
                    D = dom[d]
                    D["hosts"].add(host_label(h))
                    D["sources"].add(k)
                    D["apis"][s["api"]] += 1
                    D["kinds"][kk] += 1
                    for w in s["wrappers"]:
                        D["wrappers"][w] += 1
    for a, c in wc.items():
        for h in c["static"] | c["args"]:
            d = registrable(h)
            D = dom[d]
            D["contracts"].add(a)
            if h in c["static"]:
                D["contracts_static"].add(a)
            if c["deployer"]:
                D["deployers"].add(c["deployer"])
            D["hosts"].add(host_label(h))
    for o in ran:
        for d in {registrable(h) for h in o["hosts"]}:
            if not is_real(d):
                continue
            D = dom[d]
            D["txs"] += 1
            D["tx_contracts"].add(o["to"])
            D["web_fail"] += o["fail"] == "web"
            D["soft_fail"] += o["fail"] == "soft"
            D["trouble"] += trouble(o)
            D["disagree"] += o["v_disagree"] > 0
            D["rotated"] += o["rounds"] > 1

    def publishable(d, D):
        if d.startswith("*."):
            return True               # a collapsed platform, never a tenant
        return len(D["deployers"]) >= MIN_DEPLOYERS or operator(d) is not None

    n_wc = len(wc)
    n_tx = len(ran)
    rows = []
    for d, D in dom.items():
        allc = D["contracts"] | D["tx_contracts"]
        rows.append({"domain": d if publishable(d, D) else None, "_d": d, "operator": operator(d) or "",
                     "hosts": len(D["hosts"]), "sources": len(D["sources"]), "contracts": len(allc),
                     "contracts_pct": pct(len(allc), n_wc), "contracts_static": len(D["contracts_static"]),
                     "deployers": len(D["deployers"]), "txs": D["txs"], "txs_pct": pct(D["txs"], n_tx),
                     "web_fail_pct": pct(D["web_fail"], D["txs"]), "soft_fail_pct": pct(D["soft_fail"], D["txs"]),
                     "trouble_pct": pct(D["trouble"], D["txs"]), "disagree_pct": pct(D["disagree"], D["txs"]),
                     "rotated_pct": pct(D["rotated"], D["txs"]),
                     "get_share": pct(D["apis"]["get"] + D["apis"]["request"] + D["apis"]["post"], sum(D["apis"].values())),
                     "render_share": pct(D["apis"]["render"] + D["apis"]["get_webpage"], sum(D["apis"].values())),
                     "strict_eq_share": pct(D["wrappers"]["strict_eq"], sum(D["wrappers"].values())),
                     "_hosts": sorted(D["hosts"])})
    rows.sort(key=lambda r: (-r["contracts"], -r["txs"], r["_d"]))
    published = [r for r in rows if r["domain"]]
    other = [r for r in rows if not r["domain"]]
    S["domains_total"] = len(rows)
    S["domains_published"] = len(published)
    S["domains_other"] = len(other)
    S["domains_other_contracts"] = len({a for r in other for a in (dom[r["_d"]]["contracts"] | dom[r["_d"]]["tx_contracts"])})

    # concentration (contracts that reach each domain; a contract counts once per domain)
    pairs = Counter()
    for a, c in wc.items():
        for d in {registrable(h) for h in c["static"] | c["args"]}:
            pairs[d] += 1
    tot = sum(pairs.values())
    shares = sorted((v / tot for v in pairs.values()), reverse=True)
    S["dependency_pairs"] = tot
    S["hhi_domains"] = round(sum(s * s for s in shares), 4)
    S["effective_domains"] = round(1 / S["hhi_domains"], 1) if S["hhi_domains"] else None
    S["top5_domain_share_pct"] = round(100 * sum(shares[:5]), 1)
    S["top10_domain_share_pct"] = round(100 * sum(shares[:10]), 1)

    with open(os.path.join(DATA, "domains.csv"), "w", newline="") as f:
        cols = ["rank", "domain", "operator", "hosts", "sources", "contracts", "contracts_pct", "contracts_static",
                "deployers", "txs", "txs_pct", "web_fail_pct", "soft_fail_pct", "trouble_pct", "disagree_pct",
                "rotated_pct", "get_share", "render_share", "strict_eq_share"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for i, r in enumerate(published, 1):
            w.writerow(dict(r, rank=i))
        agg = {"rank": "", "domain": f"other ({len(other)} domains)", "operator": "",
               "hosts": sum(r["hosts"] for r in other), "sources": sum(r["sources"] for r in other),
               "contracts": S["domains_other_contracts"], "contracts_pct": pct(S["domains_other_contracts"], n_wc),
               "txs": sum(r["txs"] for r in other)}
        w.writerow(agg)

    # ---- blast radius
    probe = load_probe()
    prow = probe_table(probe, TARGETS) if probe else []
    prov_of_host = {r["host"]: r["provider"] for r in prow}

    def units(h):
        d = registrable(h)
        return {"host": host_label(h), "domain": d, "operator": operator(d) or d,
                "provider": prov_of_host.get(h)}

    blast = defaultdict(lambda: defaultdict(lambda: {"contracts": set(), "sole": set(), "txs": 0}))
    for a, c in wc.items():
        hs = c["static"] | c["args"]
        if not hs:
            continue
        per_level = defaultdict(set)
        for h in hs:
            for lvl, u in units(h).items():
                if u:
                    per_level[lvl].add(u)
        for lvl, us in per_level.items():
            for u in us:
                blast[lvl][u]["contracts"].add(a)
                # sole: every host this contract is known to reach is in this unit, and it has no runtime URLs
                if not c["dyn"] and all(units(h)[lvl] == u for h in hs):
                    blast[lvl][u]["sole"].add(a)
    for o in ran:
        seen = defaultdict(set)
        for h in o["hosts"]:
            for lvl, u in units(h).items():
                if u:
                    seen[lvl].add(u)
        for lvl, us in seen.items():
            for u in us:
                blast[lvl][u]["txs"] += 1
    brows = []
    for lvl in ("host", "domain", "operator", "provider"):
        items = sorted(blast[lvl].items(), key=lambda kv: (-len(kv[1]["contracts"]), -kv[1]["txs"]))
        rank = 0
        for u, B in items:
            if lvl == "provider" and u in SKIP_PROVIDER:
                continue
            if lvl in ("host", "domain"):
                d = registrable(u if lvl == "domain" else u)
                if not d.startswith("*.") and operator(d) is None and len(dom[d]["deployers"]) < MIN_DEPLOYERS:
                    continue
            if lvl == "operator" and u not in set(operator(x) for x in dom if operator(x)) and not u.startswith("*."):
                if len(dom.get(u, {"deployers": ()})["deployers"]) < MIN_DEPLOYERS:
                    continue
            rank += 1
            if rank > 25:
                break
            brows.append({"level": lvl, "rank": rank, "unit": u, "contracts": len(B["contracts"]),
                          "contracts_pct_of_web": pct(len(B["contracts"]), n_wc), "sole_dependency": len(B["sole"]),
                          "txs": B["txs"], "txs_pct_of_web": pct(B["txs"], n_tx)})
    with open(os.path.join(DATA, "blast_radius.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(brows[0].keys()))
        w.writeheader()
        w.writerows(brows)
    S["blast_top"] = {lvl: [b for b in brows if b["level"] == lvl][:5] for lvl in ("host", "domain", "operator", "provider")}
    # provider coverage: share of (contract, host) pairs whose host was probed
    cov_n = cov_k = 0
    for a, c in wc.items():
        for h in c["static"] | c["args"]:
            cov_n += 1
            cov_k += h in prov_of_host
    S["probe_coverage_pairs_pct"] = pct(cov_k, cov_n)
    S["probe_coverage_txs_pct"] = pct(sum(1 for o in ran if any(h in prov_of_host for h in o["hosts"])), S["obs_txs_with_host"])

    # ---- probe table and volatility vs trouble
    if prow:
        with open(os.path.join(DATA, "probe_endpoints.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(prow[0].keys()))
            w.writeheader()
            w.writerows(prow)
        host_obs = defaultdict(lambda: [0, 0])
        for o in ran:
            for h in set(o["hosts"]):
                host_obs[h][0] += 1
                host_obs[h][1] += trouble(o)
        pts = []
        for r in prow:
            n, t = host_obs.get(r["host"], (0, 0))
            if n >= 10 and r["raw_changes"] is not None:
                pts.append({"host": r["host"], "n": n, "trouble_pct": pct(t, n), "raw_changes": r["raw_changes"],
                            "mask_changes": r["mask_changes"], "agree_raw": r["agree_raw"]})
        S["volatility_points"] = pts
        if len(pts) >= 6:
            S["spearman_raw_vs_trouble"] = spearman([p["raw_changes"] for p in pts], [p["trouble_pct"] for p in pts])
            S["spearman_mask_vs_trouble"] = spearman([p["mask_changes"] for p in pts], [p["trouble_pct"] for p in pts])
        # contracts and observed transactions that reach an endpoint which failed in every probe round
        dead = {r["host"] for r in prow if r["ok_rounds"] == 0}
        S["probe_dead_hosts"] = sorted(dead)
        S["contracts_reaching_dead_host"] = sum(1 for c in wc.values() if (c["static"] | c["args"]) & dead)
        S["contracts_reaching_dead_host_pct"] = pct(S["contracts_reaching_dead_host"], n_wc)
        S["txs_reaching_dead_host"] = sum(1 for o in ran if set(o["hosts"]) & dead)
        S["contracts_per_dead_host"] = {h: sum(1 for c in wc.values() if h in (c["static"] | c["args"])) for h in sorted(dead)}
        # summary numbers of the probe
        S["probe"] = {
            "endpoints": len(prow), "transactions": probe["run"].get("transactions") or sum(1 for s in probe["run"]["steps"] if s.get("tx")),
            "failed_every_round": sum(1 for r in prow if r["ok_rounds"] == 0),
            "failed_some_round": sum(1 for r in prow if 0 < r["ok_rounds"] < r["probes"]),
            "raw_changed_any": sum(1 for r in prow if r["raw_changes"]),
            "canon_changed_any": sum(1 for r in prow if r["canon_changes"]),
            "mask_changed_any": sum(1 for r in prow if r["mask_changes"]),
            "stable_endpoints": sum(1 for r in prow if r["raw_changes"] == 0),
            "bot_walls": sum(1 for r in prow if r["bot_wall_markers"] or r["error_cause"] == "WEBPAGE_LOAD_FAILED"
                             and str(r["statuses"]).split("/")[0] in ("401", "403", "429")),
            "agree_raw_n": sum(1 for r in prow if r["agree_raw"]),
            "agree_raw_unanimous": sum(1 for r in prow if "unanimous" in r["agree_raw"] and "rounds" not in r["agree_raw"]),
            "providers": dict(Counter(r["provider"] for r in prow)),
            "leader_fetch_s_median": _median([r["leader_fetch_s"] for r in prow if r["leader_fetch_s"] is not None]),
        }
    json.dump(S, open(os.path.join(DATA, "summary.json"), "w"), indent=1, default=list)
    print(json.dumps({k: S[k] for k in ("sources_with_web", "contracts_with_web", "obs_txs_ran_nondet", "effective_domains")}))


def _median(v):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else round((v[m - 1] + v[m]) / 2, 2)


if __name__ == "__main__":
    main()
