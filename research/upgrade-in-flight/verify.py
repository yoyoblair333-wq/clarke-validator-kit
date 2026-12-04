#!/usr/bin/env python3
"""Independent checker for research/upgrade-in-flight.

Offline checks:
  1. every excerpt file exists and matches its SHA-256 in MANIFEST.json; same for kit data copies
  2. every phrase listed in data/citations.json appears in its saved excerpt
  3. the state table covers every (upgrade type, phase) pair once, each cell has a basis and
     citations, every cited id exists, and a cell is marked 'unknown' wherever its text says
     'not determinable'
  4. every headline number is recomputed from the saved kit files with code separate from
     scripts/build.py, compared with data/numbers.json, and looked up in README.md
Online (optional): --online WORKDIR re-reads each excerpt's lines from clones at the pinned commits.
Exit status 0 only if every check passes.
"""
import csv, hashlib, json, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
PHASES = ["pending", "first-round", "accepted", "appeal", "finalized"]
BASES = {"code", "docs", "inference", "unknown", "chain"}
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def excerpts_and_manifest():
    man = json.loads((HERE / "MANIFEST.json").read_text())
    spec = json.loads((HERE / "data/citations.json").read_text())
    ids = [c["id"] for c in spec["citations"]]
    check(len(ids) == len(set(ids)), "duplicate citation ids")
    check(set(ids) == set(man["excerpts"]), "citation ids and manifest excerpts differ")
    for c in spec["citations"]:
        e = man["excerpts"].get(c["id"])
        if not e:
            continue
        p = HERE / e["file"]
        check(p.exists(), f"{c['id']}: excerpt file missing")
        if not p.exists():
            continue
        check(sha(p) == e["sha256"], f"{c['id']}: excerpt hash mismatch")
        text = p.read_text()
        check(f"commit {spec['repos'][c['repo']]['commit']}" in text, f"{c['id']}: excerpt header lacks pinned commit")
        for q in c["quotes"]:
            check(q in text, f"{c['id']}: phrase not in saved excerpt: {q!r}")
    for f, e in man["kit_data"].items():
        p = HERE / e["file"]
        check(p.exists() and sha(p) == e["sha256"], f"kit data hash mismatch: {f}")
    return spec, man


def table(spec):
    rows = list(csv.DictReader(open(HERE / "data/state_table.csv")))
    ids = {c["id"] for c in spec["citations"]}
    types = list(dict.fromkeys(r["upgrade_type"] for r in rows))
    seen = {(r["upgrade_type"], r["phase"]) for r in rows}
    check(len(rows) == len(seen), "duplicate table cells")
    for t in types:
        for p in PHASES:
            check((t, p) in seen, f"table missing cell: {t} / {p}")
    for r in rows:
        where = f"{r['upgrade_type']} / {r['phase']}"
        check(r["phase"] in PHASES, f"unknown phase {where}")
        b = set(r["basis"].split("+"))
        check(b and b <= BASES, f"bad basis {r['basis']} at {where}")
        cites = [x for x in r["citations"].split(";") if x]
        check(cites, f"no citation at {where}")
        for x in cites:
            check(x in ids, f"unknown citation {x} at {where}")
        check(len(r["behaviour"]) > 5, f"empty behaviour at {where}")
        if "not determinable" in r["behaviour"]:
            check("unknown" in b, f"says not determinable but basis lacks 'unknown' at {where}")
    return rows, types


def recompute(rows, types):
    k = HERE / "data/sources/kit"
    fh = json.loads((k / "full-history__data__stats.json").read_text())
    ups = list(csv.reader(open(k / "upgrade-keys__data__upgrades.csv")))[1:]
    fac = list(csv.reader(open(k / "upgrade-keys__data__facets.csv")))[1:]
    B, D = fh["bradbury"], fh["d3"]
    blocks = sorted({int(u[1]) for u in ups})
    r = {
        "bradbury_txs": B["txs"], "bradbury_finalized": B["finalized"], "bradbury_cancelled": B["cancelled"],
        "bradbury_open_at_scan_head": B["txs"] - B["finalized"] - B["cancelled"],
        "bradbury_appeals": B["appeals"]["count"], "bradbury_appeals_overturned": B["appeals"]["overturned"],
        "d3_txs": D["txs"], "d3_finalized": D["finalized"], "d3_cancelled": D["cancelled"],
        "d3_left_open": D["txs"] - D["finalized"] - D["cancelled"], "d3_last_block": D["last_block"],
        "bradbury_first_block": B["first_block"],
        "upgraded_events_after_creation": len(ups), "upgrade_transactions": len({u[2] for u in ups}),
        "upgrade_blocks": blocks,
        "blocks_from_d3_last_event_to_first_upgrade": blocks[0] - D["last_block"],
        "blocks_from_d3_last_event_to_last_upgrade": blocks[-1] - D["last_block"],
        "upgrades_on_bradbury_or_clarke": sum(u[0].lower() not in ("0xd8fba96c0dbb0257028dbc0107060b958e5c7113",
                                                                    "0x2e2766cbc3e5e61ce93bbcdcbb3eacb82082a019") for u in ups),
        "facetset_after_setup": sum(int(f[-1]) for f in fac), "staking_contracts_scanned": len(fac),
    }
    n = json.loads((HERE / "data/numbers.json").read_text())
    for key, v in r.items():
        check(n.get(key) == v, f"numbers.json {key}={n.get(key)} but recomputed {v}")
    wp = fh["weight_params_onchain"]
    check(wp["bradbury"]["block"] < B["first_block"] and wp["d3"]["block"] < D["first_block"]
          and fh["clarke"]["consensus_events"] == 0, "weight params not all before first tx")
    import datetime as dt
    man = json.loads((HERE / "MANIFEST.json").read_text())
    t060 = dt.datetime.fromisoformat(man["docs_dates"]["content/validators/changelog/v0.6.0.mdx"]["committed"])
    t0 = dt.datetime.fromisoformat(B["first_time"].replace("Z", "+00:00"))
    mins = round((t060 - t0).total_seconds() / 60)
    check(n["minutes_bradbury_first_tx_to_v060_docs"] == mins, "minutes to v0.6.0 docs mismatch")
    readme = (HERE / "README.md").read_text()
    def fmt(x):
        return f"{x:,}"
    must = [fmt(r[x]) for x in ("bradbury_txs", "bradbury_finalized", "d3_txs", "d3_finalized", "d3_cancelled",
                                "d3_last_block", "bradbury_first_block",
                                "blocks_from_d3_last_event_to_first_upgrade", "blocks_from_d3_last_event_to_last_upgrade")]
    must += [fmt(b) for b in blocks] + [fmt(wp["bradbury"]["block"]), fmt(wp["d3"]["block"])]
    must += [f"{r['bradbury_txs']:,} / {r['bradbury_finalized']:,} / {r['bradbury_cancelled']} / {r['bradbury_open_at_scan_head']}",
             f"{r['d3_txs']:,} / {r['d3_finalized']:,} / {r['d3_cancelled']:,} / **{r['d3_left_open']}**",
             f"| {r['bradbury_appeals']} / {r['bradbury_appeals_overturned']} |",
             f"| {mins} |", f"| {len(rows)} / {sum(bool(x['citations']) for x in rows)} |",
             f"| {sum('unknown' in x['basis'] for x in rows)} |",
             f"{len(types)} upgrade kinds × {len(PHASES)} phases, {len(rows)} cells",
             f"{len(json.loads((HERE / 'data/citations.json').read_text())['citations'])} excerpts"]
    for s in must:
        check(s in readme, f"README lacks recomputed value {s!r}")
    # every citation id used in README exists
    ids = {c["id"] for c in json.loads((HERE / "data/citations.json").read_text())["citations"]}
    for m in set(re.findall(r"\(([GSCD]\d+(?:, [GSCD]\d+)*)\)", readme)):
        for x in m.split(", "):
            check(x in ids, f"README cites unknown id {x}")


def online(work):
    spec = json.loads((HERE / "data/citations.json").read_text())
    man = json.loads((HERE / "MANIFEST.json").read_text())
    clone = {"genvm": "genvm", "studio": "genlayer-studio", "docs": "genlayer-docs"}
    for c in spec["citations"]:
        e = man["excerpts"][c["id"]]
        repo = pathlib.Path(work) / clone[c["repo"]]
        src = subprocess.run(["git", "-C", str(repo), "show", f"{spec['repos'][c['repo']]['commit']}:{c['path']}"],
                             capture_output=True, text=True, check=True).stdout.splitlines()
        a, b = e["lines"]
        saved = [l[7:] for l in (HERE / e["file"]).read_text().splitlines() if not l.startswith("#")]
        check(saved == src[a - 1:b], f"{c['id']}: saved lines differ from pinned source")


def main():
    spec, _ = excerpts_and_manifest()
    rows, types = table(spec)
    recompute(rows, types)
    if "--online" in sys.argv:
        online(sys.argv[sys.argv.index("--online") + 1])
    for f in fails:
        print("FAIL", f)
    print(f"{'OK' if not fails else 'FAILED'}: {len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
