#!/usr/bin/env python3
"""Draw docs/rainfall_vs_threshold.png: season rainfall at the four demo points, 2010-2024, from the
two sources glsat reads, against each policy's trigger. Data: the 15-year answers captured through a
studionet probe contract (tests/fixtures/*_clim.json.gz). Also prints the table the README uses.

    python scripts/make_chart.py
"""
import gzip
import json
from decimal import Decimal
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
OUT = ROOT / "docs" / "rainfall_vs_threshold.png"

POWER_C, ERA5_C = "#257de0", "#f47230"          # categorical slots 1 and 2 (validated: CVD dE 26.6)
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

# site: title, window (month-day), peril, threshold mm, demo years -> what the live contract did
SITES = {
    "il": ("Illinois corn belt, 1 Jun-31 Jul", ("06-01", "07-31"), "drought", 110,
           {2012: "paid", 2014: "no claim"}),
    "zm": ("Southern Province, Zambia, 15 Jan-15 Mar", ("01-15", "03-15"), "drought", 185,
           {2024: "paid", 2023: "no claim"}),
    "ke": ("Marsabit, northern Kenya, Oct-Dec", ("10-01", "12-31"), "drought", 85,
           {2022: "paid", 2021: "sources disagree"}),
    "pk": ("Dadu, Sindh, Pakistan, August", ("08-01", "08-31"), "flood", 245,
           {2022: "paid", 2021: "no claim"}),
}
YEARS = list(range(2010, 2025))


def load(name):
    return json.loads(gzip.decompress((FIX / f"{name}.json.gz").read_bytes()), parse_float=Decimal)


def season_totals(site):
    a, b = SITES[site][1]
    p = load(f"power_{site}_clim")["properties"]["parameter"]["PRECTOTCORR"]
    p = {k[:4] + "-" + k[4:6] + "-" + k[6:]: v for k, v in p.items()}
    e = load(f"era5_{site}_clim")["daily"]
    e = dict(zip(e["time"], e["precipitation_sum"]))
    rows = []
    for y in YEARS:
        s, t = f"{y}-{a}", f"{y}-{b}"
        rows.append((y, float(sum(v for k, v in p.items() if s <= k <= t)),
                     float(sum(v for k, v in e.items() if s <= k <= t))))
    return rows


def main():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.6), dpi=150)
    table = []
    for ax, site in zip(axes.flat, SITES):
        title, _, peril, thr, demo = SITES[site]
        rows = season_totals(site)
        w = 0.36
        for i, (y, p, e) in enumerate(rows):
            ax.bar(i - w / 2 - 0.02, p, w, color=POWER_C, linewidth=0, zorder=3)
            ax.bar(i + w / 2 + 0.02, e, w, color=ERA5_C, linewidth=0, zorder=3)
            table.append((site, y, round(p, 2), round(e, 2)))
        top = max(max(p, e) for _, p, e in rows)
        ax.axhline(thr, color=INK, linewidth=1.2, zorder=4)
        side = "below" if peril == "drought" else "at or above"
        for i, (y, p, e) in enumerate(rows):
            if y in demo:
                ax.annotate(f"{y}\n{demo[y]}", xy=(i, max(p, e)), xytext=(i, max(p, e) + top * 0.10),
                            ha="center", va="bottom", fontsize=8, color=INK, fontweight="bold",
                            arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8), zorder=6)
        ax.set_ylim(0, top * 1.32)
        ax.set_xticks(range(len(rows)))
        ax.set_xticklabels([str(y)[2:] if y not in demo else f"'{str(y)[2:]}" for y, _, _ in rows])
        for lab, (y, _, _) in zip(ax.get_xticklabels(), rows):
            if y in demo:
                lab.set_color(INK)
                lab.set_fontweight("bold")
        ax.set_title(title, loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=18)
        ax.text(0, 1.015, f"{peril} policy: pays when season rain is {side} {thr} mm (black line)",
                transform=ax.transAxes, fontsize=8.5, color=INK2, va="bottom")
        ax.set_ylabel("season rainfall, mm")
        ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.tick_params(length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, color=POWER_C), plt.Rectangle((0, 0), 1, 1, color=ERA5_C),
               plt.Line2D([0], [0], color=INK, lw=1.2)]
    fig.legend(handles, ["NASA POWER (MERRA-2)", "ECMWF ERA5 (Open-Meteo archive)", "policy trigger"],
               loc="upper left", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.005, 0.955))
    fig.suptitle("Season rainfall 2010-2024 at the four demo policies, from the two sources the contract reads",
                 x=0.01, y=0.985, ha="left", fontsize=12, color=INK, fontweight="bold")
    fig.text(0.01, 0.005, "Years on the x-axis ('12 = 2012). Bold years were replayed live on GenLayer studionet. "
             "Data captured through a studionet probe contract on 4 Dec 2026 (tests/fixtures).",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.92))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, facecolor="white")
    print("wrote", OUT)
    print(json.dumps(table))


if __name__ == "__main__":
    main()
