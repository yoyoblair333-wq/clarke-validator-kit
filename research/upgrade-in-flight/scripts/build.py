#!/usr/bin/env python3
"""Build numbers.json, timeline.json, STATE_TABLE.md and the timeline chart from the
saved sources in data/sources/ (offline). Usage: python3 scripts/build.py [--no-chart]"""
import csv, datetime as dt, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
K = HERE / "data/sources/kit"
PHASES = ["pending", "first-round", "accepted", "appeal", "finalized"]
BRADBURY_CONSENSUS = "0x0f4f0e05475723790e4a2ed0598370783c300926"
D3_CONSENSUS = "0x2e2766cbc3e5e61ce93bbcdcbb3eacb82082a019"
D3_STAKING = "0xd8fba96c0dbb0257028dbc0107060b958e5c7113"


def load():
    fh = json.loads((K / "full-history__data__stats.json").read_text())
    census = json.loads((K / "chain-census__data__census.json").read_text())
    ups = list(csv.DictReader(open(K / "upgrade-keys__data__upgrades.csv")))
    facets = list(csv.DictReader(open(K / "upgrade-keys__data__facets.csv")))
    appeals = json.loads((K / "appeal-window__data__stats.json").read_text())
    man = json.loads((HERE / "MANIFEST.json").read_text())
    return fh, census, ups, facets, appeals, man


def utc(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def numbers():
    fh, census, ups, facets, appeals, man = load()
    b, d3 = fh["bradbury"], fh["d3"]
    w = fh["weight_params_onchain"]
    up_blocks = sorted({int(u["block"]) for u in ups})
    proxies = sorted({u["proxy"].lower() for u in ups})
    dd = man["docs_dates"]
    n = {
        "bradbury_first_block": b["first_block"], "bradbury_first_time": b["first_time"],
        "bradbury_last_block": b["last_block"], "scan_head_block": fh["scan"]["blocks"][1],
        "bradbury_txs": b["txs"], "bradbury_finalized": b["finalized"], "bradbury_cancelled": b["cancelled"],
        "bradbury_open_at_scan_head": b["txs"] - b["finalized"] - b["cancelled"],
        "bradbury_appeals": b["appeals"]["count"], "bradbury_appeals_overturned": b["appeals"]["overturned"],
        "d3_first_block": d3["first_block"], "d3_last_block": d3["last_block"], "d3_last_time": d3["last_time"],
        "d3_txs": d3["txs"], "d3_finalized": d3["finalized"], "d3_cancelled": d3["cancelled"],
        "d3_left_open": d3["txs"] - d3["finalized"] - d3["cancelled"],
        "d3_appeals": d3["appeals"]["count"],
        "upgraded_events_after_creation": len(ups), "upgrade_transactions": len({u["tx"] for u in ups}),
        "upgrade_blocks": up_blocks, "upgraded_proxies": proxies,
        "upgrades_on_bradbury_or_clarke": sum(1 for u in ups if u["proxy"].lower() not in (D3_STAKING, D3_CONSENSUS)),
        "blocks_from_d3_last_event_to_first_upgrade": up_blocks[0] - d3["last_block"],
        "blocks_from_d3_last_event_to_last_upgrade": up_blocks[-1] - d3["last_block"],
        "upgrades_inside_d3_activity": sum(1 for x in up_blocks if d3["first_block"] <= x <= d3["last_block"]),
        "facetset_after_setup": sum(int(f["facetset_after_setup"]) for f in facets), "staking_contracts_scanned": len(facets),
        "weight_param_blocks": {"d3": [w["d3"]["block"]], "bradbury": [w["bradbury"]["block"]], "clarke": w["clarke"]["blocks"]},
        "weight_params_before_first_tx": {
            "d3": w["d3"]["block"] < d3["first_block"], "bradbury": w["bradbury"]["block"] < b["first_block"],
            "clarke": fh["clarke"]["consensus_events"] == 0},
        "docs_v060_added_utc": utc(dd["content/validators/changelog/v0.6.0.mdx"]["committed"]).strftime("%Y-%m-%dT%H:%MZ"),
        "docs_v061_added_utc": utc(dd["content/validators/changelog/v0.6.1.mdx"]["committed"]).strftime("%Y-%m-%dT%H:%MZ"),
        "appealed_txs_timed": appeals["appealed_transactions"],
    }
    n["minutes_bradbury_first_tx_to_v060_docs"] = round((utc(dd["content/validators/changelog/v0.6.0.mdx"]["committed"]) - utc(b["first_time"])).total_seconds() / 60)
    rows = []
    for s in census["staking_contracts"]:
        c = s.get("consensus_contract_paired_by_date")
        if not c:
            continue
        rows.append({"consensus": c, "staking": s["staking"], "known_as": s.get("known_as"),
                     "active": s["consensus_active"], "new_transaction_events": s["new_transaction_events"],
                     "finalized_events": s["finalized_events"],
                     "events_gap": s["new_transaction_events"] - s["finalized_events"]})
    n["consensus_contracts_with_transactions"] = len(rows)
    n["census_rows"] = rows
    return n


def table_md():
    rows = list(csv.DictReader(open(HERE / "data/state_table.csv")))
    types = list(dict.fromkeys(r["upgrade_type"] for r in rows))
    out = ["# Version-straddling state table", "",
           "Each cell: what happens to a transaction in that phase when that kind of upgrade lands. "
           "Basis: `code` = read in pinned public source, `docs` = pinned GenLayer docs, `inference` = follows from cited facts, "
           "`unknown` = not determinable from public code. Citation ids point to `data/sources/code/<id>.txt`. "
           "Generated from [`data/state_table.csv`](data/state_table.csv) by `scripts/build.py`.", ""]
    for t in types:
        out += [f"## {t}", "", "| Phase | What happens | Basis | Sources |", "|---|---|---|---|"]
        for p in PHASES:
            r = next(r for r in rows if r["upgrade_type"] == t and r["phase"] == p)
            out.append(f"| {p} | {r['behaviour']} | {r['basis']} | {', '.join(r['citations'].split(';'))} |")
        out.append("")
    (HERE / "STATE_TABLE.md").write_text("\n".join(out))


def chart(n):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    C = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"]  # kit's validated palette
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.spines.top": False, "axes.spines.right": False})
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 7.6), gridspec_kw={"height_ratios": [1.25, 1]})
    # Panel 1: deployments by date (census), node release docs date
    rows = n["census_rows"]
    year = 2026

    def span(s):
        parts = [p.strip() for p in s.replace("–", "-").split(" - ")] if "–" in s or " - " in s else [s, s]
        f = lambda x: dt.datetime(year, int(x[:2]), int(x[3:5]))
        return f(parts[0]), f(parts[-1]) + dt.timedelta(days=1)

    for i, r in enumerate(rows):
        a, b = span(r["active"])
        name = r["known_as"] or r["consensus"][:10] + "…"
        name = "Bradbury" if name == "Bradbury" else ("retired d3" if "d3" in name else name)
        col = C[0] if name == "Bradbury" else (C[1] if name == "retired d3" else "#9c9c9c")
        a1.barh(i, (b - a).days, left=a, height=0.55, color=col)
        a1.text(b + dt.timedelta(hours=10), i, f"{r['new_transaction_events']:,} tx events, gap {r['events_gap']:,}",
                va="center", fontsize=8, color=INK)
        a1.text(a - dt.timedelta(hours=10), i, name, va="center", ha="right", fontsize=8, color=INK)
    rel = dt.datetime.fromisoformat(n["docs_v060_added_utc"].replace("Z", "")).replace(tzinfo=None)
    a1.axvline(rel, color=C[4], lw=1.5, ls="--")
    a1.text(rel - dt.timedelta(days=1), len(rows) + 0.9, "node v0.6.0 + v0.6.1 changelogs (Phase 3, GenVM v0.6.0-rc17)\nadded to docs on Nov 25, about 30 min after Bradbury's first tx",
            fontsize=8, color=INK, ha="right", va="top")
    a1.set_yticks([]); a1.set_ylim(-0.7, len(rows) + 1.0)
    a1.set_xlim(dt.datetime(2026, 9, 4), dt.datetime(2026, 12, 20))
    a1.grid(axis="x", color=GRID); a1.set_axisbelow(True)
    a1.set_title("Consensus deployments on chain 4221 that ran transactions (dates of first/last event, UTC)\n"
                 "'gap' = NewTransaction minus TransactionFinalized events; cancellations not subtracted",
                 loc="left", fontsize=9.5, color=INK)
    # Panel 2: blocks, d3 and Bradbury, on-chain change events
    spans = [("retired d3", n["d3_first_block"], n["d3_last_block"], C[1]),
             ("Bradbury", n["bradbury_first_block"], n["bradbury_last_block"], C[0])]
    for i, (lab, s, e, col) in enumerate(spans):
        a2.barh(i, e - s, left=s, height=0.45, color=col)
        a2.text(max(s, 641000) + 1000, i + 0.3, lab, ha="left", va="bottom", fontsize=8, color=INK)
    a2.barh(2, 0, left=0)
    a2.text(n["weight_param_blocks"]["clarke"][0] + 2500, 2, "Clarke: parameters set, 0 transactions", ha="left", va="center", fontsize=8, color=INK)
    for x in n["upgrade_blocks"]:
        a2.plot([x], [0], marker="v", ms=10, color=C[4], mec="white", mew=1.5, zorder=3)
    a2.annotate("2 upgrade txs (3 Upgraded events)\non d3 proxies, after its last tx",
                xy=(n["upgrade_blocks"][0], 0), xytext=(n["upgrade_blocks"][1] + 1500, -0.5),
                fontsize=8, color=INK, ha="center", va="center")
    wp = [(n["weight_param_blocks"]["d3"][0], 0), (n["weight_param_blocks"]["bradbury"][0], 1)] + \
         [(x, 2) for x in n["weight_param_blocks"]["clarke"]]
    for x, y in wp:
        a2.plot([x], [y], marker="o", ms=8, color=C[3], mec="white", mew=1.5, zorder=3)
    a2.plot([], [], marker="o", ls="", color=C[3], label="SetValidatorWeightParams (all before first tx)")
    a2.plot([], [], marker="v", ls="", color=C[4], label="Upgraded (proxy implementation swap)")
    a2.legend(loc="upper left", fontsize=8, frameon=False)
    a2.set_xlim(640000, 815000); a2.set_ylim(-0.9, 3.2); a2.set_yticks([])
    a2.grid(axis="x", color=GRID); a2.set_axisbelow(True)
    a2.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1000:.0f}k"))
    a2.set_xlabel("block number (d3 bar starts at block 48,833, cut off here)", color=INK2)
    a2.set_title("Change events vs transaction activity (blocks 640k to scan head 807,454): "
                 "no on-chain change landed while Bradbury had transactions", loc="left", fontsize=9.5, color=INK)
    fig.tight_layout()
    (HERE / "charts").mkdir(exist_ok=True)
    fig.savefig(HERE / "charts/timeline.png", dpi=150)


def main():
    n = numbers()
    (HERE / "data/numbers.json").write_text(json.dumps(n, indent=1) + "\n")
    tl = sorted([{"block": x, "event": "Upgraded on retired d3 proxy"} for x in n["upgrade_blocks"]] +
                [{"block": v[0] if k != "clarke" else x, "event": f"SetValidatorWeightParams {k}"}
                 for k, v in n["weight_param_blocks"].items() for x in v] +
                [{"block": n["d3_first_block"], "event": "d3 first consensus event"},
                 {"block": n["d3_last_block"], "event": "d3 last consensus event"},
                 {"block": n["bradbury_first_block"], "event": "Bradbury first consensus event"},
                 {"block": n["bradbury_last_block"], "event": "Bradbury last consensus event in scan"}],
                key=lambda e: e["block"])
    (HERE / "data/timeline.json").write_text(json.dumps(tl, indent=1) + "\n")
    table_md()
    if "--no-chart" not in sys.argv:
        chart(n)
    print(json.dumps({k: v for k, v in n.items() if k != "census_rows"}, indent=0))


if __name__ == "__main__":
    main()
