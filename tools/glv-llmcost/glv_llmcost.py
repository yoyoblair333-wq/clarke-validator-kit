#!/usr/bin/env python3
"""glv-llmcost: what your GenLayer validator spends on its LLM provider, per vote,
per contract, per model and per day, and an alert before the credit runs out.

  prices    show the price table and check its source excerpts (offline)
  report    price the token bills in saved receipts and/or GenVM's stats.sqlite
  what-if   how the bill moves if the appeal rate or the committee size changes
  watch     one alert pass for cron: spend rate, remaining credit, fallback share

Never opens node.env, a keystore or any API key. Never sends a transaction.
stats.sqlite is opened read-only. The only network use is the optional alert
(Telegram or a webhook) in `watch`.
"""
import argparse
import datetime as dt
import glob
import gzip
import hashlib
import json
import os
import re
import sqlite3
import stat
import statistics
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PRICES = os.path.join(HERE, "data", "prices.json")
LLM_CHAIN = os.path.join(HERE, "..", "llm-chain")

# Paths this tool must never open, whatever the operator passes.
SECRET_PATH = re.compile(r"(node\.env|keystore|\.ssh|passw|telegram\.token$|\.key$)", re.I)

# Bradbury load per validator, from the kit's verdict-cost study (README, section 4):
# 238 transactions in 8.9 hours, 5 seats each, 47 validators seated.
BRADBURY_SEATS_PER_DAY = 238 * 5 / 47 / 8.9 * 24
BRADBURY_SOURCE = "research/verdict-cost README: 238 tx in 8.9 h, 5 seats each, 47 validators (Bradbury)"


class Refused(Exception):
    pass


def guard_path(p):
    """Refuse secret-looking paths before anything is opened."""
    if p and SECRET_PATH.search(os.path.basename(os.path.realpath(p))) or (p and SECRET_PATH.search(p)):
        raise Refused("refusing to open %s: glv-llmcost never reads keys, keystores or node.env" % p)
    return p


# --------------------------------------------------------------------------- prices

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class Prices:
    def __init__(self, path=DEFAULT_PRICES, extra=None):
        guard_path(path)
        with open(path) as fh:
            self.doc = json.load(fh)
        self.path = path
        self.version = self.doc.get("version", "?")
        self.models = dict(self.doc["models"])
        self.extra_names = set()
        if extra:
            guard_path(extra)
            with open(extra) as fh:
                add = json.load(fh)
            for k, v in (add.get("models") or add).items():
                v = dict(v)
                v.setdefault("ids", [k])
                v["kind"] = "operator"
                self.models[k] = v
                self.extra_names.add(k)
        self._by_id = {}
        for k, v in self.models.items():
            for i in v.get("ids") or [k]:
                self._by_id[i.lower()] = k

    def check_sources(self):
        """[(model, ok, message)] -- every excerpt must exist and hash to the recorded value."""
        base = os.path.dirname(self.path)
        out = []
        for k, v in sorted(self.doc["models"].items()):
            src = os.path.join(base, v["source"])
            if not os.path.exists(src):
                out.append((k, False, "source excerpt missing: %s" % v["source"]))
                continue
            got = sha256_file(src)
            out.append((k, got == v.get("source_sha256"),
                        "%s sha256 %s" % (v["source"], "ok" if got == v.get("source_sha256") else "MISMATCH")))
        return out

    @staticmethod
    def normalize(label):
        s = str(label or "").strip().lower()
        if s.startswith("policy:"):
            s = s.split(":", 1)[1]
            if s.startswith("prd-"):
                s = s[4:]
        if "/" in s:
            s = s.rsplit("/", 1)[1]
        return s

    def model_of(self, label):
        """Billed label -> price-table key, or None (unpriced). Exact id match only."""
        return self._by_id.get(self.normalize(label))

    def rate(self, key, when=None):
        """(in, out) per 1M tokens at time `when` (aware datetime or None = peak/conservative)."""
        m = self.models[key]
        i, o = float(m["in"]), float(m["out"])
        pk = m.get("peak")
        if pk and when is not None:
            w = when.astimezone(dt.timezone.utc)
            peak = w.weekday() < 5 and any(a <= w.hour < b for a, b in pk["utc_hours"])
            if not peak:
                f = float(pk["offpeak_factor"])
                i, o = i * f, o * f
        return i, o

    def cost(self, label, tin, tout, when=None):
        key = self.model_of(label)
        if key is None:
            return None
        i, o = self.rate(key, when)
        return (tin * i + tout * o) / 1e6


# --------------------------------------------------------------------------- receipts

def _open_any(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def iter_input_files(paths):
    for p in paths:
        guard_path(p)
        if os.path.isdir(p):
            for f in sorted(glob.glob(os.path.join(p, "*.json")) + glob.glob(os.path.join(p, "*.jsonl"))
                            + glob.glob(os.path.join(p, "*.jsonl.gz"))):
                yield guard_path(f)
        else:
            yield p


def iter_docs(path):
    """JSON objects in a .json (object, list, or RPC envelope) or .jsonl[.gz] file."""
    with _open_any(path) as fh:
        if path.endswith(".json"):
            try:
                d = json.load(fh)
            except ValueError:
                return
            items = d if isinstance(d, list) else [d]
            for x in items:
                if isinstance(x, dict) and isinstance(x.get("result"), dict) and "jsonrpc" in x:
                    x = x["result"]
                yield x
        else:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue


def parse_time(s):
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _node_labels(nc):
    nc = nc if isinstance(nc, dict) else {}
    if "primary_model" in nc:
        p = (nc.get("primary_model") or {}).get("model")
        s = (nc.get("secondary_model") or {}).get("model")
    else:
        p, s = nc.get("model"), None
    return nc.get("address"), p, s


def seats_from_tx(tx):
    """One dict per seat of a GenLayer Studio receipt (consensus_history), idle seats included.

    The per-seat LLM bill lives at execution_stats.llm.tokens, keyed
    "node-<address>/<billed model label>" -> {input, output, total} (as decoded by
    research/proof-of-model pom/decode.py)."""
    out = []
    rounds = (tx.get("consensus_history") or {}).get("consensus_results") or []
    when = parse_time(tx.get("created_at"))
    for ri, cr in enumerate(rounds):
        leaders = cr.get("leader_result") or []
        leaders = [leaders] if isinstance(leaders, dict) else list(leaders)
        for rec in leaders + list(cr.get("validator_results") or []):
            addr, prim, sec = _node_labels(rec.get("node_config"))
            toks = ((rec.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
            bills = []
            for k, v in sorted(toks.items()):
                label = k.split("/", 1)[1] if "/" in k else k
                bills.append((label, int((v or {}).get("input") or 0), int((v or {}).get("output") or 0)))
            out.append({"tx": tx.get("hash"), "contract": (tx.get("to_address") or "").lower() or None,
                        "time": when, "round": ri, "mode": rec.get("mode"), "validator": (addr or "").lower(),
                        "primary": prim, "secondary": sec, "vote": rec.get("vote"), "bills": bills,
                        "appealed": bool(tx.get("appealed"))})
    return out


def seats_from_kit_record(r):
    """A seat line from the kit's research seat files (research/proof-of-model data/seats.jsonl.gz)."""
    bills = []
    if r.get("tokens_in") is not None:
        for lab in str(r.get("billed_label") or r.get("label") or "").split("|"):
            bills.append((lab, int(r["tokens_in"]), int(r.get("tokens_out") or 0)))
            break  # the kit file sums all labels into one pair; keep it as one bill
    return [{"tx": r.get("tx"), "contract": "group:" + str(r.get("source") or "?"), "time": parse_time(r.get("created_at")),
             "round": r.get("round", 0), "mode": r.get("mode"), "validator": str(r.get("vid") or "").lower(),
             "primary": r.get("label"), "secondary": None, "vote": r.get("vote"), "bills": bills, "appealed": False}]


def load_seats(paths):
    seats, txs, files = [], {}, 0
    for f in iter_input_files(paths):
        files += 1
        for d in iter_docs(f):
            if not isinstance(d, dict):
                continue
            if "consensus_history" in d:
                h = d.get("hash")
                if h in txs:
                    continue
                txs[h] = {"rounds": len((d.get("consensus_history") or {}).get("consensus_results") or []),
                          "appealed": bool(d.get("appealed")), "contract": (d.get("to_address") or "").lower()}
                seats.extend(seats_from_tx(d))
            elif "tokens_in" in d and "vid" in d:
                seats.extend(seats_from_kit_record(d))
                txs.setdefault(d.get("tx"), {"rounds": None, "appealed": False, "contract": None})
    return seats, txs, files


# --------------------------------------------------------------------------- pricing seats

def price_seat(seat, prices):
    """Adds cost, tokens, fallback flags to a seat. cost None if any bill is unpriced."""
    tin = sum(b[1] for b in seat["bills"])
    tout = sum(b[2] for b in seat["bills"])
    cost, fb_cost, unpriced = 0.0, 0.0, []
    prim = Prices.normalize(seat.get("primary"))
    for lab, i, o in seat["bills"]:
        c = prices.cost(lab, i, o, seat.get("time"))
        if c is None:
            unpriced.append(lab)
            continue
        cost += c
        if prim and Prices.normalize(lab) != prim:
            fb_cost += c
    seat["tin"], seat["tout"] = tin, tout
    seat["billed"] = bool(seat["bills"])
    seat["cost"] = None if unpriced else cost
    seat["unpriced"] = unpriced
    seat["fallback"] = any(prim and Prices.normalize(l) != prim for l, _, _ in seat["bills"])
    seat["fallback_cost"] = fb_cost
    seat["model"] = "|".join(sorted({prices.model_of(l) or ("unpriced:" + l) for l, _, _ in seat["bills"]})) or None
    return seat


def pseudonyms(seats):
    addrs = sorted({s["validator"] for s in seats if s["validator"]})
    return {a: "V%02d" % (i + 1) for i, a in enumerate(addrs)}


def short(addr):
    return addr if not addr or len(addr) < 14 or not addr.startswith("0x") else addr[:8] + "..." + addr[-4:]


# --------------------------------------------------------------------------- what-if model

def seats_profile(seats, txs):
    """Measured inputs for the what-if model, from the whole network sample."""
    billed = [s for s in seats if s["cost"] is not None]
    leaders = [s for s in seats if s["mode"] == "leader"]
    validators = [s for s in seats if s["mode"] == "validator"]
    nrounds = [t["rounds"] for t in txs.values() if t.get("rounds")]
    per_round_val = {}
    for s in validators:
        per_round_val.setdefault((s["tx"], s["round"]), 0)
        per_round_val[(s["tx"], s["round"])] += 1

    def mean_cost(group):  # idle / no-bill seats count as zero: they ran no LLM call
        vals = [(s["cost"] or 0.0) for s in group if s["cost"] is not None or not s["billed"]]
        return sum(vals) / len(vals) if vals else 0.0
    return {
        "tx": len(txs), "rounds_per_tx": (sum(nrounds) / len(nrounds)) if nrounds else 1.0,
        "appeal_rate": (sum(1 for t in txs.values() if t.get("appealed")) / len(txs)) if txs else 0.0,
        "committee": statistics.median(per_round_val.values()) if per_round_val else 5,
        "leader_cost": mean_cost(leaders), "validator_cost": mean_cost(validators),
        "billed_seats": len(billed),
    }


def tx_cost(p, rounds, n, appeal, success, revote_seats=None):
    """Expected LLM cost of one transaction for the whole network.

    rounds x (1 leader + n validator seats) + appeal x (n + 2) validator seats
    + appeal x success x (1 leader + (2n + 1) validator seats).
    Idle seats are inside the measured per-seat means."""
    rv = (2 * n + 1) if revote_seats is None else revote_seats
    cl, cv = p["leader_cost"], p["validator_cost"]
    return (rounds * (cl + n * cv) + appeal * (n + 2) * cv + appeal * success * (cl + rv * cv))


def what_if(p, appeal=None, committee=None, rounds=None, success=0.5, revote_seats=None):
    base = tx_cost(p, p["rounds_per_tx"], p["committee"], p["appeal_rate"], success, None)
    new = tx_cost(p, p["rounds_per_tx"] if rounds is None else rounds,
                  p["committee"] if committee is None else committee,
                  p["appeal_rate"] if appeal is None else appeal, success, revote_seats)
    return new / base if base else None


# --------------------------------------------------------------------------- GenVM stats.sqlite

def read_stats(path):
    """GenVM's cumulative per-provider/model counters, opened read-only.

    Table and key format from genvm-llm-default.lua (genlayerlabs/genvm abb71bf8, Teardown):
    provider_stats(provider_model = "<backend>/<model>", error_count, input_tokens, output_tokens,
    total_tokens, cache_read_tokens, cache_write_tokens, image_units)."""
    guard_path(path)
    uri = "file:%s?mode=ro" % urllib.parse.quote(os.path.abspath(path))
    con = sqlite3.connect(uri, uri=True)
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(provider_stats)")]
        want = [c for c in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "error_count")
                if c in cols]
        rows = con.execute("SELECT provider_model, %s FROM provider_stats" % ", ".join(want)).fetchall()
    finally:
        con.close()
    out = {}
    for r in rows:
        d = dict(zip(want, r[1:]))
        out[r[0]] = {"in": int(d.get("input_tokens") or 0), "out": int(d.get("output_tokens") or 0),
                     "cache_read": int(d.get("cache_read_tokens") or 0),
                     "cache_write": int(d.get("cache_write_tokens") or 0), "errors": int(d.get("error_count") or 0)}
    return out


def stats_model_label(key):
    """'openrouter/deepseek/deepseek-v3.2' -> model part after the backend name."""
    return key.split("/", 1)[1] if "/" in key else key


def primary_models(config_path):
    """The first model GenVM tries for each request shape, as 'backend/model' keys.

    Uses llm-chain's try-order reader (tools/llm-chain). Keys are treated as present
    without being looked at: no environment variable or key file is read."""
    guard_path(config_path)
    sys.path.insert(0, os.path.abspath(LLM_CHAIN))
    try:
        import glv_llm_chain as lc
    finally:
        sys.path.pop(0)

    class NoKeys:      # key_state() -> "unknown" -> backend treated as usable; nothing is read
        known = False

        def has(self, name):
            return False
    cfg = lc.load_yaml(config_path)
    order = lc.try_order(cfg, NoKeys())
    firsts = {}
    for shape, cands in order.items():
        if cands:
            firsts[shape] = "%s/%s" % (cands[0].backend, cands[0].name)
    return firsts


def diff_stats(now, before):
    """Per-key token deltas. A counter that went down means the file was recreated: take `now`."""
    out = {}
    for k, v in now.items():
        b = before.get(k) or {}
        d = {f: v[f] - b.get(f, 0) for f in ("in", "out", "cache_read", "cache_write", "errors")}
        if any(x < 0 for x in d.values()):
            d = dict(v)
        out[k] = d
    return out


def price_stats(rows, prices, primaries=None, when=None):
    total, fb, unpriced, by_model = 0.0, 0.0, {}, {}
    prim = set((primaries or {}).values())
    for k, v in sorted(rows.items()):
        c = prices.cost(stats_model_label(k), v["in"], v["out"], when)
        if c is None:
            if v["in"] or v["out"]:
                unpriced[k] = v
            continue
        total += c
        by_model[k] = {"cost": c, "in": v["in"], "out": v["out"], "primary": (k in prim) if prim else None}
        if prim and k not in prim:
            fb += c
    return {"cost": total, "fallback_cost": fb, "by_model": by_model, "unpriced": unpriced}


# --------------------------------------------------------------------------- report

def fmt_int(x):
    return "{:,}".format(int(round(x)))


def fmt_units(x):
    if x is None:
        return "n/a"
    return ("%.6f" % x) if x < 0.01 else ("%.4f" % x) if x < 10 else "{:,.2f}".format(x)


def build_report(seats, txs, prices, validator=None, seats_per_day=None, pseudo=False):
    for s in seats:
        price_seat(s, prices)
    names = pseudonyms(seats) if pseudo else {}
    vname = lambda a: names.get(a, a)  # noqa: E731
    net = [s for s in seats if s["billed"]]
    priced_net = [s for s in net if s["cost"] is not None]
    mine, v = net, None
    if validator:
        v = validator.lower()
        if pseudo and re.fullmatch(r"v\d+", v):
            inv = {b.lower(): a for a, b in names.items()}
            v = inv.get(v, v)
        mine = [s for s in net if s["validator"] == v]
    priced = [s for s in mine if s["cost"] is not None]

    def agg(group, key):
        d = {}
        for s in group:
            k = key(s)
            e = d.setdefault(k, {"votes": 0, "tin": 0, "tout": 0, "cost": 0.0})
            e["votes"] += 1
            e["tin"] += s["tin"]
            e["tout"] += s["tout"]
            e["cost"] += s["cost"]
        return d

    tot_cost = sum(s["cost"] for s in priced)
    tot_in = sum(s["tin"] for s in priced)
    tot_out = sum(s["tout"] for s in priced)
    net_costs = sorted(s["cost"] for s in priced_net)
    net_median = statistics.median(net_costs) if net_costs else None
    my_mean = (tot_cost / len(priced)) if priced else None
    lead = [s["cost"] for s in priced if s["mode"] == "leader"]
    val = [s["cost"] for s in priced if s["mode"] == "validator"]
    times = [s["time"] for s in seats if s["time"]]
    spd = seats_per_day if seats_per_day is not None else BRADBURY_SEATS_PER_DAY
    rep = {
        "price_table": prices.version,
        "inputs": {"transactions": len(txs), "seats": len(seats), "billed_seats": len(net),
                   "validators": len({s["validator"] for s in seats if s["validator"]}),
                   "contracts": len({s["contract"] for s in seats if s["contract"]}),
                   "from": min(times).isoformat() if times else None, "to": max(times).isoformat() if times else None},
        "view": ("validator " + vname(v)) if v else "whole network sample",
        "votes": len(mine), "priced_votes": len(priced),
        "unpriced_labels": sorted({l for s in mine for l in s["unpriced"]}),
        "per_vote": {"tokens_in": tot_in / len(priced) if priced else None,
                     "tokens_out": tot_out / len(priced) if priced else None,
                     "cost": my_mean,
                     "blended_rate_per_1m": (tot_cost / (tot_in + tot_out) * 1e6) if (tot_in + tot_out) else None,
                     "vs_network_median": (my_mean / net_median) if (v and my_mean and net_median) else None,
                     "leader_mean": (sum(lead) / len(lead)) if lead else None,
                     "validator_mean": (sum(val) / len(val)) if val else None},
        "by_contract": {}, "by_model": {},
        "fallback": {"seats": sum(1 for s in mine if s["fallback"]), "of": len(mine),
                     "cost_share": (sum(s["fallback_cost"] for s in priced) / tot_cost) if tot_cost else 0.0},
        "projection": {"seats_per_day": spd,
                       "seats_per_day_source": "operator (--seats-per-day)" if seats_per_day is not None else BRADBURY_SOURCE,
                       "per_day": (my_mean * spd) if my_mean is not None else None,
                       "per_30_days": (my_mean * spd * 30) if my_mean is not None else None},
        "total_cost": tot_cost,
    }
    for k, e in sorted(agg(priced, lambda s: s["contract"] or "?").items(), key=lambda kv: -kv[1]["cost"]):
        rep["by_contract"][k] = dict(e, share=e["cost"] / tot_cost if tot_cost else 0, per_vote=e["cost"] / e["votes"])
    for k, e in sorted(agg(priced, lambda s: s["model"]).items(), key=lambda kv: -kv[1]["cost"]):
        rep["by_model"][k] = dict(e, share=e["cost"] / tot_cost if tot_cost else 0, per_vote=e["cost"] / e["votes"],
                                  out_per_vote=e["tout"] / e["votes"])
    return rep


def strip_absolute(rep):
    """Public mode: remove every absolute cost; keep tokens, rates per 1M tokens and ratios."""
    r = json.loads(json.dumps(rep))
    pv = r["per_vote"]
    for k in ("cost", "leader_mean", "validator_mean"):
        pv.pop(k, None)
    if rep["per_vote"].get("leader_mean") and rep["per_vote"].get("validator_mean"):
        pv["leader_vs_validator"] = rep["per_vote"]["leader_mean"] / rep["per_vote"]["validator_mean"]
    r.pop("total_cost", None)
    r["projection"].pop("per_day", None)
    r["projection"].pop("per_30_days", None)
    cheapest = min((e["per_vote"] for e in rep["by_model"].values()), default=None)
    for grp in ("by_contract", "by_model"):
        for k, e in r[grp].items():
            e.pop("cost", None)
            pvv = e.pop("per_vote", None)
            if grp == "by_model" and cheapest:
                e["per_vote_vs_cheapest"] = pvv / cheapest
            if grp == "by_contract" and rep["per_vote"]["cost"]:
                e["per_vote_vs_average"] = pvv / rep["per_vote"]["cost"]
    r["public"] = True
    return r


def print_report(rep, out, public=False):
    w = out.write
    i = rep["inputs"]
    w("glv-llmcost report   price table %s (list price per 1M tokens)\n" % rep["price_table"])
    w("Inputs: %d transactions, %d seats (%d with an LLM bill), %d validators, %d contracts\n"
      % (i["transactions"], i["seats"], i["billed_seats"], i["validators"], i["contracts"]))
    if i["from"]:
        w("        %s to %s\n" % (i["from"][:16].replace("T", " "), i["to"][:16].replace("T", " ") + " UTC"))
    w("View:   %s, %d votes with an LLM bill (%d priced)\n" % (rep["view"], rep["votes"], rep["priced_votes"]))
    if rep["unpriced_labels"]:
        w("        UNPRICED (not in the price table, left out, never guessed): %s\n" % ", ".join(rep["unpriced_labels"]))
    pv = rep["per_vote"]
    w("\nPer vote\n")
    if pv["tokens_in"] is None:
        w("  no priced votes\n")
        return
    w("  tokens in / out (mean)     %s / %s\n" % (fmt_int(pv["tokens_in"]), fmt_int(pv["tokens_out"])))
    w("  blended rate               %.3f per 1M tokens\n" % pv["blended_rate_per_1m"])
    if pv.get("vs_network_median"):
        w("  vs the network's median vote  %.2fx\n" % pv["vs_network_median"])
    if public:
        if pv.get("leader_vs_validator"):
            w("  a leader seat costs        %.2fx a validator seat\n" % pv["leader_vs_validator"])
    else:
        w("  cost per vote (mean)       %s price units\n" % fmt_units(pv["cost"]))
        if pv["leader_mean"] is not None and pv["validator_mean"]:
            w("  leader / validator seat    %s / %s  (%.2fx)\n" % (fmt_units(pv["leader_mean"]), fmt_units(pv["validator_mean"]),
                                                               pv["leader_mean"] / pv["validator_mean"]))
    w("\nBy contract\n")
    for k, e in list(rep["by_contract"].items())[:10]:
        tail = ("%.2fx the average vote" % e["per_vote_vs_average"]) if public else ("%s per vote" % fmt_units(e["per_vote"]))
        w("  %-22s %4d votes  %5.1f%% of spend  %s\n" % (short(k), e["votes"], 100 * e["share"], tail))
    w("\nBy model (billed label, priced)\n")
    for k, e in list(rep["by_model"].items())[:15]:
        tail = ("%.1fx the cheapest model's vote" % e["per_vote_vs_cheapest"]) if public else ("%s per vote" % fmt_units(e["per_vote"]))
        w("  %-24s %4d votes  %5.1f%% of spend  out/vote %6s  %s\n" % (k[:24], e["votes"], 100 * e["share"],
                                                                     fmt_int(e["out_per_vote"]), tail))
    f = rep["fallback"]
    w("\nFallback: %d of %d votes billed a model other than the seat's configured primary (%.1f%% of spend)\n"
      % (f["seats"], f["of"], 100 * f["cost_share"]))
    p = rep["projection"]
    if public:
        w("\nProjection: %.1f votes a day (%s); currency totals are shown only without --public\n"
          % (p["seats_per_day"], p["seats_per_day_source"]))
    else:
        w("\nProjection at %.1f votes a day (%s)\n" % (p["seats_per_day"], p["seats_per_day_source"]))
        w("  per day %s   per 30 days %s   price units (computed locally, list price)\n"
          % (fmt_units(p["per_day"]), fmt_units(p["per_30_days"])))


# --------------------------------------------------------------------------- alerts

def read_secret_file(path):
    """Telegram bot token: root/owner-only file, kept in memory only."""
    st = os.stat(path)
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise Refused("%s must be readable by its owner only (chmod 600)" % path)
    with open(path) as fh:
        return fh.read().strip()


def post_json(url, payload, timeout=15):
    p = urllib.parse.urlparse(url)
    local = p.hostname in ("127.0.0.1", "localhost", "::1")
    if p.scheme != "https" and not (p.scheme == "http" and local):
        raise Refused("alert URLs must be https:// (http only to localhost)")
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"content-type": "application/json",
                                                                       "user-agent": "glv-llmcost/1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def send_alert(text, alerts, a):
    sent = []
    if a.webhook:
        post_json(a.webhook, {"source": "glv-llmcost", "text": text, "alerts": alerts})
        sent.append("webhook")
    if a.telegram_token_file and a.telegram_chat:
        tok = read_secret_file(a.telegram_token_file)
        try:
            post_json("%s/bot%s/sendMessage" % (a.telegram_api_base.rstrip("/"), tok),
                      {"chat_id": a.telegram_chat, "text": text})
        except Exception as e:  # never let the token reach output
            raise Refused("Telegram send failed: %s" % type(e).__name__)
        sent.append("telegram")
    return sent


def load_state(path):
    if path and os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return {"snapshots": [], "alerts": {}, "balance": None}


def save_state(path, st):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(st, fh)
    os.replace(tmp, path)


def watch(a, prices, out):
    now = parse_time(a.now) if a.now else dt.datetime.now(dt.timezone.utc)
    st = load_state(a.state)
    findings = []
    rate_per_day, fb_share, spent_since_balance = None, None, None
    if a.stats:
        rows = read_stats(a.stats)
        prim = primary_models(a.llm_config) if a.llm_config else None
        snaps = [s for s in st["snapshots"] if (now - parse_time(s["t"])).total_seconds() >= a.min_interval * 3600]
        if snaps:
            ref = snaps[-1]
            hours = (now - parse_time(ref["t"])).total_seconds() / 3600
            delta = price_stats(diff_stats(rows, ref["rows"]), prices, prim, None)
            rate_per_day = delta["cost"] / hours * 24 if hours > 0 else None
            fb_share = (delta["fallback_cost"] / delta["cost"]) if (prim and delta["cost"]) else None
        b = st.get("balance")
        if a.balance is not None and (not b or b["value"] != a.balance):
            st["balance"] = b = {"value": a.balance, "set_at": now.isoformat(), "baseline": rows}
        if b:
            spent_since_balance = price_stats(diff_stats(rows, b["baseline"]), prices, None, None)["cost"]
        st["snapshots"] = (st["snapshots"] + [{"t": now.isoformat(), "rows": rows}])[-200:]
    elif a.receipts:
        seats, _, _ = load_seats(a.receipts)
        v = (a.validator or "").lower()
        if a.pseudonymize and re.fullmatch(r"v\d+", v):
            v = {b.lower(): x for x, b in pseudonyms(seats).items()}.get(v, v)
        lo = now - dt.timedelta(hours=a.window_hours)
        win = [price_seat(s, prices) for s in seats if s["time"] and lo <= s["time"] <= now and (not v or s["validator"] == v)]
        win = [s for s in win if s["billed"] and s["cost"] is not None]
        c = sum(s["cost"] for s in win)
        rate_per_day = c / a.window_hours * 24
        fb_share = (sum(s["fallback_cost"] for s in win) / c) if c else 0.0
        if a.balance is not None:
            spent_since_balance = 0.0
            st["balance"] = {"value": a.balance, "set_at": now.isoformat(), "baseline": {}}

    def add(key, sev, msg):
        findings.append({"key": key, "severity": sev, "message": msg})
    if rate_per_day is None:
        add("no-rate", "INFO", "Not enough history for a spend rate yet (need a snapshot at least %.1f h old)." % a.min_interval)
    elif a.max_daily is not None and rate_per_day > a.max_daily:
        add("rate", "WARN", "LLM spend rate is %.2fx your daily limit%s."
            % (rate_per_day / a.max_daily, "" if a.public else " (%s per day against %s)" % (fmt_units(rate_per_day), fmt_units(a.max_daily))))
    if spent_since_balance is not None and st.get("balance"):
        remaining = st["balance"]["value"] - spent_since_balance
        days = (remaining / rate_per_day) if rate_per_day else None
        if remaining <= 0:
            add("credit", "FAIL", "Estimated provider credit is used up%s."
                % ("" if a.public else " (%s spent since you set %s)" % (fmt_units(spent_since_balance), fmt_units(st["balance"]["value"]))))
        elif a.min_balance is not None and remaining < a.min_balance:
            add("credit", "WARN", "Estimated credit left is %.0f%% of your floor%s." % (100 * remaining / a.min_balance,
                "" if a.public else " (%s against %s)" % (fmt_units(remaining), fmt_units(a.min_balance))))
        if days is not None and remaining > 0 and days < a.min_days:
            add("runway", "WARN", "At the current rate the credit lasts about %.1f days (floor %.1f)." % (days, a.min_days))
    if fb_share is not None and a.max_fallback_share is not None and fb_share > a.max_fallback_share:
        add("fallback", "WARN", "%.0f%% of recent LLM spend went to fallback models (limit %.0f%%): the primary is failing "
            "or out of credit, and the fallback may cost more per vote." % (100 * fb_share, 100 * a.max_fallback_share))

    due = []
    for f in findings:
        if f["severity"] == "INFO":
            continue
        last = st["alerts"].get(f["key"])
        if not last or (now - parse_time(last)).total_seconds() >= a.realert_hours * 3600:
            due.append(f)
    for f in findings:
        out.write("[%s] %s\n" % (f["severity"], f["message"]))
    sent = []
    if due:
        text = "glv-llmcost on %s:\n%s" % (a.node_name, "\n".join("- " + f["message"] for f in due))
        if a.dry_run:
            out.write("DRY RUN, would send:\n%s\n" % text)
        else:
            sent = send_alert(text, due, a)
            for f in due:
                st["alerts"][f["key"]] = now.isoformat()
    if a.state and not a.dry_run:
        save_state(a.state, st)
    worst = max([{"INFO": 0, "WARN": 1, "FAIL": 2}[f["severity"]] for f in findings] or [0])
    return worst, {"rate_per_day": rate_per_day, "fallback_share": fb_share, "findings": findings, "sent": sent}


# --------------------------------------------------------------------------- CLI

def main(argv=None, out=None):
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="glv-llmcost", description=__doc__.split("\n")[0])
    ap.add_argument("--prices", default=DEFAULT_PRICES, help="price table (default: data/prices.json)")
    ap.add_argument("--prices-extra", help="your own extra prices (JSON {model: {in, out, ids}}), marked operator-supplied")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("prices", help="show the price table and check its source excerpts")

    def inputs(p):
        p.add_argument("--receipts", nargs="*", default=[], help="saved receipts: .json / .jsonl[.gz] files or folders")
        p.add_argument("--validator", help="your validator address (or V01.. with --pseudonymize)")
        p.add_argument("--pseudonymize", action="store_true", help="show validators as V01, V02, ...")
    pr = sub.add_parser("report", help="price the token bills")
    inputs(pr)
    pr.add_argument("--stats", help="GenVM stats.sqlite (opened read-only)")
    pr.add_argument("--llm-config", help="genvm-module-llm.yaml, to tell primary from fallback models in stats.sqlite")
    pr.add_argument("--seats-per-day", type=float, help="votes your node casts a day (default: Bradbury measurement)")
    pr.add_argument("--public", action="store_true", help="no absolute costs: tokens, rates per 1M tokens, ratios only")
    pr.add_argument("--json", action="store_true")

    pw = sub.add_parser("what-if", help="relative change of the bill if appeals or committee size change")
    inputs(pw)
    pw.add_argument("--appeal-rate", type=float, nargs="*", default=[0.02, 0.10, 0.25])
    pw.add_argument("--committee", type=int, nargs="*", default=[5, 7, 9])
    pw.add_argument("--appeal-success", type=float, default=0.5, help="share of appeals that trigger a re-vote (assumed 0.5)")
    pw.add_argument("--revote-seats", type=int, help="seats of the re-vote after a successful appeal (default 2N+1)")
    pw.add_argument("--json", action="store_true")

    pa = sub.add_parser("watch", help="one alert pass (cron)")
    inputs(pa)
    pa.add_argument("--stats", help="GenVM stats.sqlite (read-only)")
    pa.add_argument("--llm-config")
    pa.add_argument("--state", help="small JSON state file (token counters only, no secrets)")
    pa.add_argument("--max-daily", type=float, help="alert when spend per day exceeds this (price units)")
    pa.add_argument("--balance", type=float, help="credit your provider dashboard shows now (price units); "
                    "glv-llmcost subtracts what it sees spent after this point")
    pa.add_argument("--min-balance", type=float)
    pa.add_argument("--min-days", type=float, default=3.0)
    pa.add_argument("--max-fallback-share", type=float, default=0.25)
    pa.add_argument("--min-interval", type=float, default=1.0, help="hours between snapshots used for the rate")
    pa.add_argument("--window-hours", type=float, default=24.0, help="receipt window for the rate")
    pa.add_argument("--realert-hours", type=float, default=6.0)
    pa.add_argument("--webhook")
    pa.add_argument("--telegram-token-file")
    pa.add_argument("--telegram-chat")
    pa.add_argument("--telegram-api-base", default="https://api.telegram.org")
    pa.add_argument("--node-name", default=os.uname().nodename if hasattr(os, "uname") else "validator")
    pa.add_argument("--now", help=argparse.SUPPRESS)
    pa.add_argument("--dry-run", action="store_true")
    pa.add_argument("--public", action="store_true", help="messages carry ratios only, no absolute amounts")
    a = ap.parse_args(argv)

    try:
        prices = Prices(a.prices, a.prices_extra)
        if a.cmd == "prices":
            out.write("Price table %s, fetched %s. %s\n\n" % (prices.version, prices.doc.get("fetched_utc"), prices.doc["unit"]))
            out.write("%-24s %9s %9s  %-9s %s\n" % ("model", "in/1M", "out/1M", "kind", "source"))
            for k, v in sorted(prices.models.items(), key=lambda kv: -(kv[1]["out"])):
                out.write("%-24s %9g %9g  %-9s %s\n" % (k, v["in"], v["out"], v.get("kind"), v.get("source", "operator file")))
            bad = [c for c in prices.check_sources() if not c[1]]
            out.write("\nSource excerpts: %s\n" % ("all %d hashes match" % len(prices.check_sources()) if not bad
                                                    else "; ".join(c[2] for c in bad)))
            age = (dt.date.today() - dt.date.fromisoformat(prices.doc["fetched_utc"])).days
            if age > 60:
                out.write("WARNING: prices are %d days old; re-read the provider pages\n" % age)
            return 1 if bad else 0

        if a.cmd == "report":
            if not a.receipts and not a.stats:
                raise Refused("give --receipts and/or --stats")
            if a.receipts:
                seats, txs, _ = load_seats(a.receipts)
                rep = build_report(seats, txs, prices, a.validator, a.seats_per_day, a.pseudonymize)
                if a.public:
                    rep = strip_absolute(rep)
                if a.json:
                    out.write(json.dumps(rep, indent=1, default=str) + "\n")
                else:
                    print_report(rep, out, a.public)
            if a.stats:
                rows = read_stats(a.stats)
                prim = primary_models(a.llm_config) if a.llm_config else None
                ps = price_stats(rows, prices, prim)
                out.write("\nstats.sqlite (cumulative since GenVM created the file)\n")
                for k, e in sorted(ps["by_model"].items(), key=lambda kv: -kv[1]["cost"]):
                    share = e["cost"] / ps["cost"] if ps["cost"] else 0
                    tag = "" if e["primary"] is None else ("primary" if e["primary"] else "FALLBACK")
                    absolute = "" if a.public else "  %s units" % fmt_units(e["cost"])
                    out.write("  %-40s in %12s out %12s  %5.1f%%%s  %s\n" % (k[:40], fmt_int(e["in"]), fmt_int(e["out"]),
                                                                          100 * share, absolute, tag))
                for k in ps["unpriced"]:
                    out.write("  %-40s UNPRICED (not in the price table)\n" % k[:40])
                if prim:
                    out.write("  fallback share of spend: %.1f%%\n" % (100 * ps["fallback_cost"] / ps["cost"] if ps["cost"] else 0))
            return 0

        if a.cmd == "what-if":
            seats, txs, _ = load_seats(a.receipts)
            for s in seats:
                price_seat(s, prices)
            p = seats_profile(seats, txs)
            rows = []
            for n in a.committee:
                for ar in [p["appeal_rate"]] + list(a.appeal_rate):
                    rows.append({"committee": n, "appeal_rate": ar,
                                 "relative_spend": what_if(p, appeal=ar, committee=n, success=a.appeal_success,
                                                           revote_seats=a.revote_seats)})
            res = {"measured": {k: v for k, v in p.items() if k not in ("leader_cost", "validator_cost")},
                   "leader_vs_validator_seat": (p["leader_cost"] / p["validator_cost"]) if p["validator_cost"] else None,
                   "assumptions": {"appeal_success": a.appeal_success, "appeal_committee": "N + 2",
                                   "revote_seats": a.revote_seats or "2N + 1"},
                   "rows": rows}
            if a.json:
                out.write(json.dumps(res, indent=1) + "\n")
            else:
                m = res["measured"]
                out.write("What if (relative to the measured sample: committee %g, %.2f rounds per tx, appeal rate %.0f%%)\n"
                          % (m["committee"], m["rounds_per_tx"], 100 * m["appeal_rate"]))
                out.write("Measured: a leader seat costs %.2fx a validator seat slot (idle slots count as zero).\n"
                          % res["leader_vs_validator_seat"])
                out.write("Assumed: appeals go to N+2 validators; %.0f%% of appeals succeed and trigger a re-vote of %s seats.\n\n"
                          % (100 * a.appeal_success, a.revote_seats or "2N+1"))
                out.write("  committee  appeal rate  your LLM bill\n")
                for r in rows:
                    out.write("  %9d  %10.0f%%  %+6.1f%%  (x%.3f)\n" % (r["committee"], 100 * r["appeal_rate"],
                                                                       100 * (r["relative_spend"] - 1), r["relative_spend"]))
            return 0

        if a.cmd == "watch":
            if not a.stats and not a.receipts:
                raise Refused("give --stats (node-local) or --receipts")
            code, res = watch(a, prices, out)
            return code
    except Refused as e:
        out.write("REFUSED: %s\n" % e)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
