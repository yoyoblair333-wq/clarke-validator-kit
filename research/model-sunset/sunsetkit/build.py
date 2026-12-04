"""Build every output from saved files (no network): exposure, calendar, checks, summary, manifest.

    python3 -m sunsetkit.build
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
from collections import Counter, defaultdict

from . import calendar as cal
from . import checker, configs
from .registry import DATA, ROOT, Registry

TODAY = dt.date(2026, 12, 4)          # study date: every page in data/sources was read on this day
OUT = os.path.join(ROOT, "out")
MONO = os.path.normpath(os.path.join(ROOT, "..", "ai-monoculture", "data"))
VALIDATORS_RAW = os.path.join(MONO, "studionet_validators_raw.json")
MONO_SUMMARY = os.path.join(MONO, "summary.json")
MONO_SWEEP = os.path.join(MONO, "share_sweep.csv")
WINDOWS = {"6m": 6, "12m": 12, "18m": 18}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: str) -> str:
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def write(path: str, text: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def dump(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, default=str) + "\n"


# ---------------------------------------------------------------- studionet exposure

def studionet_exposure(reg: Registry) -> dict:
    raw = json.load(open(VALIDATORS_RAW))
    vals = raw.get("result", raw) if isinstance(raw, dict) else raw
    mono = json.load(open(MONO_SUMMARY))
    seats = mono["observed"]["answering_family_counts"]
    chains = []
    for v in vals:
        chain = configs.validator_chain(v)
        keys = []
        for mid in chain:
            m = reg.lookup(mid)
            keys.append(m.key if m else "UNKNOWN:" + mid)
        chains.append({"address": v["address"], "gateway": v["provider"], "chain_as_written": chain, "chain": keys})
    seat_by_key = Counter()
    for fam, n in seats.items():
        m = reg.lookup(fam)
        seat_by_key[m.key if m else "UNKNOWN:" + fam] += n
    return {
        "inputs": {rel(VALIDATORS_RAW): sha256(VALIDATORS_RAW), rel(MONO_SUMMARY): sha256(MONO_SUMMARY),
                   rel(MONO_SWEEP): sha256(MONO_SWEEP)},
        "note": "Chains read from Studio's validator list saved by research/ai-monoculture; seat counts are its "
                "'answering_family_counts' (2,037 seats billed for LLM tokens in 906 receipts).",
        "validators": chains,
        "answering_seats": dict(sorted(seat_by_key.items())),
    }


# ---------------------------------------------------------------- analysis

def retiring_by(m, horizon: dt.date) -> bool:
    return m.shutdown is not None and m.shutdown <= horizon


def window_by(m, horizon: dt.date) -> bool:
    return m.shutdown is None and m.earliest is not None and m.earliest <= horizon


def studionet_analysis(reg: Registry, exp: dict) -> dict:
    vals = exp["validators"]
    fams = sorted({k for v in vals for k in v["chain"]})
    seats = exp["answering_seats"]
    total_seats = sum(seats.values())
    first = Counter(v["chain"][0] for v in vals)
    anywhere = Counter(k for v in vals for k in set(v["chain"]))
    res = {"validators": len(vals), "families_configured": len(fams), "families": fams,
           "answering_seats_total": total_seats,
           "lifecycle_counts": dict(Counter(reg.by_key[k].lifecycle for k in fams)), "windows": {}}
    for name, months in WINDOWS.items():
        horizon = checker.add_months(TODAY, months)
        for kind, pred in (("announced", retiring_by), ("earliest_possible", window_by)):
            hit = [k for k in fams if pred(reg.by_key[k], horizon)]
            res["windows"].setdefault(name, {"horizon": horizon.isoformat()})[kind] = {
                "families": hit,
                "families_share": round(len(hit) / len(fams), 4),
                "validators_first_choice": sum(first[k] for k in hit),
                "validators_anywhere_in_chain": sum(1 for v in vals if set(v["chain"]) & set(hit)),
                "answering_seats": sum(seats.get(k, 0) for k in hit),
                "answering_seats_share": round(sum(seats.get(k, 0) for k in hit) / total_seats, 4),
            }
    # What happens to first choices when models drop out of every chain at once
    horizon = checker.add_months(TODAY, 18)
    announced = {k for k in fams if retiring_by(reg.by_key[k], horizon)}
    earliest = {k for k in fams if window_by(reg.by_key[k], horizon)}
    sweep = cited_sweep()
    res["first_choice_before"] = dict(sorted(first.items()))
    res["validators_with_model_anywhere"] = dict(sorted(anywhere.items()))
    res["scenarios"] = {}
    for name, gone in (("announced_18m", announced), ("announced_plus_earliest_possible_18m", announced | earliest)):
        after = Counter(next((k for k in v["chain"] if k not in gone), "NONE") for v in vals)
        top, top_n = max(after.items(), key=lambda kv: (kv[1], kv[0]))
        before_top, before_n = max(first.items(), key=lambda kv: (kv[1], kv[0]))
        res["scenarios"][name] = {
            "models_removed": sorted(gone),
            "first_choice_after": dict(sorted(after.items())),
            "moves": [{"address": v["address"], "from": v["chain"][0],
                       "to": next((k for k in v["chain"] if k not in gone), "NONE")}
                      for v in vals if v["chain"][0] in gone],
            "largest_first_choice_before": {"model": before_top, "validators": before_n,
                                            "share": round(before_n / len(vals), 4)},
            "largest_first_choice_after": {"model": top, "validators": top_n, "share": round(top_n / len(vals), 4)},
            "cited_flip_pct_at_share_before": sweep.get(round(before_n / len(vals), 2)),
            "cited_flip_pct_at_share_after": sweep.get(round(top_n / len(vals), 2)),
        }
    return res


def cited_sweep() -> dict:
    """ai-monoculture's testnet-style curve: % of transactions accepted with a changed model's answer
    when a given share of validators answers first with that model (committee 5, Bradbury stakes). Cited."""
    out = {}
    with open(MONO_SWEEP, newline="") as f:
        for r in csv.DictReader(f):
            if r["committee"] == "5" and r["mode"] == "changed" and r["population"] == "bradbury_sqrt_stake":
                out[round(float(r["share_dependent"]), 2)] = float(r["flipped_pct"])
    return out


def used_in_map(reg: Registry, exp: dict) -> dict[str, set]:
    used = defaultdict(set)
    with open(os.path.join(DATA, "references.csv"), newline="") as f:
        for r in csv.DictReader(f):
            if r["model_key"] not in reg.by_key:
                raise ValueError(f"references.csv: unknown model_key {r['model_key']}")
            used[r["model_key"]].add(r["context"])
    for v in exp["validators"]:
        for i, k in enumerate(v["chain"]):
            used[k].add("studionet_first_choice" if i == 0 else "studionet_fallback")
    return used


def context_status(reg: Registry, context: str) -> list[dict]:
    rows = []
    with open(os.path.join(DATA, "references.csv"), newline="") as f:
        for r in csv.DictReader(f):
            if r["context"] == context:
                m = reg.by_key[r["model_key"]]
                v = checker.classify(m, TODAY, 548)
                rows.append({"id": r["id_as_written"], "backend": r["backend"], "role": r["role"],
                             "model_key": m.key, "code": v.code, "date": v.date.isoformat() if v.date else ""})
    return rows


def behaviours(reg: Registry, used: dict) -> dict:
    horizon = checker.add_months(TODAY, 18)
    dated = [reg.by_key[k] for k in used if reg.by_key[k].shutdown and reg.by_key[k].shutdown <= horizon]
    return {
        "referenced_models_with_shutdown_in_or_before_window": sorted(m.key for m in dated),
        "on_retirement": dict(Counter(m.on_retirement for m in dated)),
        "redirected": sorted(m.key for m in dated if m.on_retirement == "redirect"),
        "floating_aliases_referenced": sorted(k for k in used if reg.by_key[k].lifecycle == "floating_alias"),
    }


def run_check(reg: Registry, path: str, days: int = 180) -> dict:
    fmt, entries = configs.read(path)
    rows = checker.check_entries(entries, reg, TODAY, days)
    return {"file": rel(path), "format": fmt, "today": TODAY.isoformat(), "days": days,
            "exit_code": checker.exit_code(rows), "rows": rows}


def main():
    reg = Registry()
    exp = studionet_exposure(reg)
    write(os.path.join(DATA, "studionet_exposure.json"), dump(exp))
    used = used_in_map(reg, exp)
    horizon = checker.add_months(TODAY, 18)
    events = cal.events(reg.models, used, TODAY, horizon)
    write(os.path.join(OUT, "calendar.csv"), cal.to_csv(events))
    write(os.path.join(OUT, "calendar.ics"), cal.to_ics(events))

    checks = {
        "check_genvm_default.json": os.path.join(ROOT, "examples", "genvm-module-llm.default.yaml"),
        "check_docs_greybox_default.json": os.path.join(ROOT, "examples", "greybox-docs-default.chain.yaml"),
        "check_studionet_validators.json": VALIDATORS_RAW,
    }
    check_out = {}
    for name, path in checks.items():
        res = run_check(reg, path)
        check_out[name] = res
        write(os.path.join(OUT, name), dump(res))

    sn = studionet_analysis(reg, exp)
    summary = {
        "study_date": TODAY.isoformat(),
        "calendar_horizon": horizon.isoformat(),
        "registry": {"models": len(reg.models), "lifecycle_counts": dict(Counter(m.lifecycle for m in reg.models)),
                     "with_dated_source": sum(1 for m in reg.models if m.shutdown or m.earliest)},
        "referenced_models": len(used),
        "calendar_events": dict(Counter(e["event"] for e in events)),
        "calendar_rows": len(events),
        "studionet": sn,
        "genvm_default": context_status(reg, "genvm_default"),
        "docs_greybox_default": context_status(reg, "docs_greybox_default"),
        "kit_examples": context_status(reg, "kit_example"),
        "behaviours": behaviours(reg, used),
        "checks_exit_codes": {k: v["exit_code"] for k, v in check_out.items()},
    }
    write(os.path.join(OUT, "summary.json"), dump(summary))
    return summary


PRODUCERS = {
    "data/models.csv": "hand-entered from data/sources/*.txt (each row names its source_id)",
    "data/references.csv": "hand-entered: where GenLayer software, docs, studionet and kit files name each model",
    "data/studionet_exposure.json": "sunsetkit/build.py from research/ai-monoculture/data (hashes inside)",
    "out/calendar.csv": "sunsetkit/build.py (sunsetkit/calendar.py)",
    "out/calendar.ics": "sunsetkit/build.py (sunsetkit/calendar.py)",
    "out/summary.json": "sunsetkit/build.py",
    "out/verify.txt": "verify.py (independent re-derivation)",
}


def manifest_files() -> list[str]:
    files = []
    for top in ("data", "out", "examples"):
        for dirpath, _, names in os.walk(os.path.join(ROOT, top)):
            for n in sorted(names):
                files.append(rel(os.path.join(dirpath, n)))
    return sorted(files)


def write_manifest():
    entries = {}
    for f in manifest_files():
        if f.startswith("data/sources/"):
            by = "WebFetch key lines, read 2026-12-04 (URL inside the file)"
        elif f.startswith("out/check_"):
            by = "sunsetkit/build.py: sunset checker run on the matching examples/ or ai-monoculture file"
        elif f.startswith("examples/"):
            by = "hand-written example inputs for sunset.py"
        else:
            by = PRODUCERS.get(f, "sunsetkit/build.py")
        entries[f] = {"sha256": sha256(os.path.join(ROOT, f)), "produced_by": by}
    man = {"generated": TODAY.isoformat(),
           "external_inputs": {rel(VALIDATORS_RAW): sha256(VALIDATORS_RAW), rel(MONO_SUMMARY): sha256(MONO_SUMMARY),
                               rel(MONO_SWEEP): sha256(MONO_SWEEP)},
           "files": entries}
    write(os.path.join(ROOT, "MANIFEST.json"), dump(man))


if __name__ == "__main__":
    import sys
    if "--manifest" in sys.argv:
        write_manifest()
        print("MANIFEST.json written")
        raise SystemExit(0)
    s = main()
    print(json.dumps({k: s[k] for k in ("registry", "referenced_models", "calendar_events", "checks_exit_codes")},
                     indent=1))
