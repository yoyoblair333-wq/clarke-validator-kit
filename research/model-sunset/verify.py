#!/usr/bin/env python3
"""Independent verifier. Re-derives the headline numbers from the raw inputs with its own code
(standard library only; nothing imported from sunsetkit) and compares them with out/summary.json
and out/calendar.csv. Writes out/verify.txt and exits 1 on any FAIL.

Checks:
  V1  every dated row of data/models.csv is backed by its source file (model id and date both appear there)
  V2  studionet: model families configured, re-read from Studio's validator list
  V3  studionet: announced retirements within 6/12/18 months (families, first-choice validators, seat share)
  V4  studionet: 'not sooner than' dates within 18 months
  V5  studionet: largest first-choice share after those models drop out of every chain
  V6  calendar: the same (date, model, event) set rebuilt from models.csv + references.csv + validator list
  V7  GenVM default config: grok-3 already retired, gpt-4o shutdown date
  V8  MANIFEST.json hashes (all files except out/verify.txt, which this script writes)
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
TODAY = dt.date(2026, 12, 4)
RAW = os.path.normpath(os.path.join(ROOT, "..", "ai-monoculture", "data", "studionet_validators_raw.json"))
SEATS = os.path.normpath(os.path.join(ROOT, "..", "ai-monoculture", "data", "summary.json"))
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def plus_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    day = d.day
    while True:
        try:
            return dt.date(y, m, day)
        except ValueError:
            day -= 1


def key_of(s):
    s = s.lower().strip()
    if s.startswith("policy:prd-"):
        s = s[len("policy:prd-"):]
    s = s.split("/")[-1]
    return s.replace(".", "-")


def date_forms(d):
    full = f"{MONTHS[d.month - 1]} {d.day}, {d.year}"
    short = f"{MONTHS[d.month - 1][:3]} {d.day}, {d.year}"
    return {d.isoformat(), full, short}


def load_models():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "data", "models.csv"), newline="")))
    alias = {}
    for r in rows:
        for a in [r["model_key"]] + r["aliases"].split(";"):
            if a:
                alias[key_of(a)] = r
    return rows, alias


def chains_from_raw():
    raw = json.load(open(RAW))
    out = []
    for v in raw["result"]:
        cfg = v["config"]
        if "models" in cfg:
            out.append(list(cfg["models"]))
            continue
        weights, order = {}, []

        def walk(x):
            if isinstance(x, list):
                if x and x[0] == "family_eq" and len(x) == 2:
                    if x[1] not in order:
                        order.append(x[1])
                if (len(x) == 3 and x[0] == "scale" and isinstance(x[2], list) and x[2][:1] == ["gate"]
                        and x[2][1][:1] == ["family_eq"]):
                    weights[x[2][1][1]] = x[1]
                for y in x:
                    walk(y)
        walk(cfg["policy_ir"])
        out.append(sorted(order, key=lambda f: -weights[f]))
    return out


def main():
    lines, ok = [], True

    def check(name, cond, detail):
        nonlocal ok
        ok &= bool(cond)
        lines.append(f"{'PASS' if cond else 'FAIL'}  {name}: {detail}")

    summary = json.load(open(os.path.join(ROOT, "out", "summary.json")))
    rows, alias = load_models()

    # V1 source backing
    bad = []
    srcs = {f[:3]: open(os.path.join(ROOT, "data", "sources", f), encoding="utf-8").read()
            for f in os.listdir(os.path.join(ROOT, "data", "sources")) if f.startswith("S")}
    dated = 0
    for r in rows:
        for col in ("announced", "shutdown", "earliest_retirement"):
            if not r[col]:
                continue
            dated += 1
            text = srcs.get(r["source_id"], "")
            d = dt.date.fromisoformat(r[col])
            ids = [a for a in r["aliases"].split(";") if a] + [r["model_key"]]
            if not any(f in text for f in date_forms(d)) or not any(i in text for i in ids):
                bad.append(f"{r['model_key']}.{col}")
    check("V1 dates backed by source files", not bad, f"{dated} dates checked" + (f"; missing {bad}" if bad else ""))

    # studionet
    chains = [[alias[key_of(m)]["model_key"] for m in c] for c in chains_from_raw()]
    fams = sorted({m for c in chains for m in c})
    s = summary["studionet"]
    check("V2 studionet families configured", len(fams) == s["families_configured"] and len(chains) == s["validators"],
          f"{len(fams)} families, {len(chains)} validators")
    seats_raw = json.load(open(SEATS))["observed"]["answering_family_counts"]
    seats = {}
    for fam, n in seats_raw.items():
        k = alias[key_of(fam)]["model_key"]
        seats[k] = seats.get(k, 0) + n
    total = sum(seats.values())
    by_key = {r["model_key"]: r for r in rows}
    for label, months in (("6m", 6), ("12m", 12), ("18m", 18)):
        h = plus_months(TODAY, months)
        hit = sorted(k for k in fams if by_key[k]["shutdown"] and dt.date.fromisoformat(by_key[k]["shutdown"]) <= h)
        first = sum(1 for c in chains if c[0] in hit)
        share = round(sum(seats.get(k, 0) for k in hit) / total, 4)
        got = s["windows"][label]["announced"]
        check(f"V3 announced retirements within {label}",
              hit == got["families"] and first == got["validators_first_choice"] and share == got["answering_seats_share"],
              f"{hit}, {first} first-choice validator(s), {share:.2%} of {total} answering seats")
    h18 = plus_months(TODAY, 18)
    early = sorted(k for k in fams if not by_key[k]["shutdown"] and by_key[k]["earliest_retirement"]
                   and dt.date.fromisoformat(by_key[k]["earliest_retirement"]) <= h18)
    check("V4 'not sooner than' dates within 18m", early == s["windows"]["18m"]["earliest_possible"]["families"],
          f"{early}")
    gone = set(early) | {k for k in fams if by_key[k]["shutdown"] and dt.date.fromisoformat(by_key[k]["shutdown"]) <= h18}
    cnt = {}
    for c in chains:
        nxt = next((m for m in c if m not in gone), "NONE")
        cnt[nxt] = cnt.get(nxt, 0) + 1
    top = max(cnt.values())
    got = s["scenarios"]["announced_plus_earliest_possible_18m"]["largest_first_choice_after"]
    check("V5 largest first choice after removal", top == got["validators"],
          f"{top} of {len(chains)} validators ({top / len(chains):.0%}) on {max(cnt, key=cnt.get)}")

    # V6 calendar
    used = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "data", "references.csv"), newline="")):
        used.setdefault(r["model_key"], set()).add(r["context"])
    for c in chains:
        for m in c:
            used.setdefault(m, set()).add("studionet")
    exp = set()
    for k in used:
        r = by_key[k]
        if r["shutdown"]:
            d = dt.date.fromisoformat(r["shutdown"])
            if d <= TODAY:
                exp.add((r["shutdown"], k, "ALREADY_RETIRED"))
            elif d <= h18:
                exp.add((r["shutdown"], k, "SHUTDOWN"))
        elif r["earliest_retirement"]:
            d = dt.date.fromisoformat(r["earliest_retirement"])
            if d <= TODAY:
                exp.add((r["earliest_retirement"], k, "WINDOW_OPEN"))
            elif d <= h18:
                exp.add((r["earliest_retirement"], k, "EARLIEST_RETIREMENT"))
    got = {(r["date"], r["model_key"], r["event"]) for r in csv.DictReader(open(os.path.join(ROOT, "out", "calendar.csv")))}
    ics = open(os.path.join(ROOT, "out", "calendar.ics"), encoding="utf-8").read()
    n_ev = ics.count("BEGIN:VEVENT")
    check("V6 calendar rebuilt", exp == got and n_ev == len(exp),
          f"{len(exp)} events ({sum(e[2] == 'SHUTDOWN' for e in exp)} announced shutdowns); ICS has {n_ev}")

    # V7 GenVM default
    g = {x["id"]: x for x in summary["genvm_default"]}
    check("V7 GenVM default", by_key["grok-3"]["shutdown"] == "2026-05-15" and g["grok-3"]["code"] == "RETIRED_REDIRECTED"
          and g["gpt-4o"]["date"] == by_key["gpt-4o"]["shutdown"] == "2027-01-14",
          "grok-3 retired 2026-05-15 (redirects); gpt-4o shuts down 2027-01-14")

    # V8 manifest
    man = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    wrong = []
    for f, e in man["files"].items():
        if f == "out/verify.txt":
            continue
        p = os.path.join(ROOT, f)
        if not os.path.exists(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != e["sha256"]:
            wrong.append(f)
    check("V8 manifest hashes", not wrong, f"{len(man['files']) - 1} files" + (f"; mismatched {wrong}" if wrong else ""))

    lines.append(f"\nOVERALL: {'PASS' if ok else 'FAIL'} ({sum(l.startswith('PASS') for l in lines)} of "
                 f"{sum(l[:4] in ('PASS', 'FAIL') for l in lines)} checks)")
    text = "\n".join(lines) + "\n"
    with open(os.path.join(ROOT, "out", "verify.txt"), "w") as f:
        f.write(text)
    print(text, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
