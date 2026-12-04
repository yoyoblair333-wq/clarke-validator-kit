"""Charts for the README, drawn from ../data only.   python -m webdeps.charts"""
import csv
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "charts")
C = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"]   # the kit's validated palette (slots 1,2,3,7,8)
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
OK, WARN, BAD = "#00b894", "#f4a62a", "#ec4647"            # status: reachable / partial / failed
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
                     "figure.dpi": 150, "savefig.bbox": "tight", "font.family": "DejaVu Sans"})


def rows(name):
    return list(csv.DictReader(open(os.path.join(DATA, name))))


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def concentration(S):
    b = [r for r in rows("blast_radius.csv") if r["level"] == "operator"][:15]
    b = b[::-1]
    fig, ax = plt.subplots(figsize=(8.2, 5.6))
    y = range(len(b))
    ax.barh(y, [f(r["contracts_pct_of_web"]) for r in b], 0.62, color=C[0])
    for i, r in enumerate(b):
        ax.text(f(r["contracts_pct_of_web"]) + 0.25, i, f"{r['contracts_pct_of_web']}%  ({r['contracts']})",
                va="center", fontsize=8, color=INK)
    ax.set_yticks(list(y), [r["unit"] for r in b])
    ax.set_xlabel("share of the %s web-reading contracts that reach it (%%)" % f"{S['contracts_with_web']:,}")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(f(r["contracts_pct_of_web"]) for r in b) * 1.25)
    fig.suptitle("Which organisations studionet's web-reading contracts depend on (top 15)", x=0.01, ha="left",
                 fontsize=11, color=INK)
    ax.set_title("Hosts fixed in contract code, plus hosts passed to the contract in its arguments. "
                 f"{S['contracts_runtime_only'] - S['contracts_runtime_only_with_arg_hosts']:,} more contracts fetch "
                 "only URLs chosen at run time and never seen here.", fontsize=8, color=INK2, loc="left", wrap=True)
    fig.savefig(os.path.join(OUT, "concentration.png"))
    plt.close(fig)


def url_origins(S):
    n = S["contracts_with_web"]
    parts = [("Host fixed in the code\n(literal URL or template)", S["contracts_static_host"], C[0]),
             ("Host chosen by the caller;\nseen in a transaction's arguments", S["contracts_runtime_only_with_arg_hosts"], C[3]),
             ("Host chosen at run time;\nnot seen in any argument", S["contracts_runtime_only"] - S["contracts_runtime_only_with_arg_hosts"], C[1])]
    fig, ax = plt.subplots(figsize=(8.2, 2.6))
    for i, (lab, v, col) in enumerate(parts):
        ax.barh(i, 100 * v / n, 0.6, color=col)
        ax.text(100 * v / n + 0.8, i, f"{100 * v / n:.0f}%  ({v:,} contracts)", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(3), [p[0] for p in parts], fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of web-reading contracts (%)")
    ax.grid(axis="y", visible=False)
    fig.suptitle(f"Where the URL comes from, {n:,} deployed contracts that read the web", x=0.01, ha="left",
                 fontsize=11, color=INK)
    fig.savefig(os.path.join(OUT, "url_origins.png"))
    plt.close(fig)


def trouble(S):
    T = S["trouble_by"]
    B = S["baseline"]
    from .analysis import wilson
    n0, k0 = B["llm_only_n"], B["llm_only_trouble"]
    items = [("AI only (no web call)", 100 * k0 / n0, wilson(k0, n0), n0, C[3]),
             ("Web read + AI", T["source:web_and_llm"]["pct"], T["source:web_and_llm"]["ci95"], T["source:web_and_llm"]["n"], C[3]),
             ("Web read, no AI: all", T["no_ai:all"]["pct"], T["no_ai:all"]["ci95"], T["no_ai:all"]["n"], C[0]),
             ("   ... fetched with GET (raw HTTP)", T["no_ai_api:get"]["pct"], T["no_ai_api:get"]["ci95"], T["no_ai_api:get"]["n"], C[0]),
             ("   ... rendered in a browser", T["no_ai_api:render"]["pct"], T["no_ai_api:render"]["ci95"], T["no_ai_api:render"]["n"], C[0]),
             ("   ... compared with strict_eq", T["no_ai_wrapper:strict_eq"]["pct"], T["no_ai_wrapper:strict_eq"]["ci95"], T["no_ai_wrapper:strict_eq"]["n"], C[0]),
             ("   ... compared by a coded validator", T["no_ai_wrapper:custom_validator"]["pct"], T["no_ai_wrapper:custom_validator"]["ci95"], T["no_ai_wrapper:custom_validator"]["n"], C[0])]
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    for i, (lab, p, ci, n, col) in enumerate(items):
        ax.barh(i, p, 0.6, color=col)
        ax.plot(ci, [i, i], color=INK, lw=1)
        ax.text(ci[1] + 1, i, f"{p:.1f}%  (n = {n:,})", va="center", fontsize=8, color=INK)
    ax.set_yticks(range(len(items)), [x[0] for x in items], fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 75)
    ax.set_xlabel("transactions with consensus trouble (%): a validator disagreed or timed out, or a second round was needed; line = 95% interval")
    ax.xaxis.label.set_size(8)
    ax.grid(axis="y", visible=False)
    fig.suptitle("How often a non-deterministic transaction ran into consensus trouble on studionet", x=0.01,
                 ha="left", fontsize=11, color=INK)
    fig.savefig(os.path.join(OUT, "consensus_trouble.png"))
    plt.close(fig)


def blast(S):
    b = rows("blast_radius.csv")
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.6))
    for ax, lvl, title in ((axs[0], "domain", "one domain down"), (axs[1], "provider", "one CDN / network down (probed hosts only)")):
        r = [x for x in b if x["level"] == lvl][:10][::-1]
        y = list(range(len(r)))
        ax.barh([i + 0.19 for i in y], [f(x["contracts_pct_of_web"]) for x in r], 0.36, color=C[0], label="contracts that reach it")
        ax.barh([i - 0.19 for i in y], [f(x["txs_pct_of_web"]) for x in r], 0.36, color=C[1], label="observed web transactions")
        for i, x in enumerate(r):
            ax.text(f(x["contracts_pct_of_web"]) + 0.3, i + 0.19, f"{x['contracts_pct_of_web']}%", va="center", fontsize=7, color=INK)
            ax.text(f(x["txs_pct_of_web"]) + 0.3, i - 0.19, f"{x['txs_pct_of_web']}%", va="center", fontsize=7, color=INK)
        ax.set_yticks(y, [x["unit"] for x in r], fontsize=8)
        ax.set_title(title, fontsize=9.5, color=INK, loc="left")
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("% of web-reading contracts / of observed web transactions", fontsize=8)
        ax.set_xlim(0, max(max(f(x["contracts_pct_of_web"]), f(x["txs_pct_of_web"])) for x in r) * 1.25)
    axs[0].legend(loc="lower right", fontsize=8, frameon=False)
    fig.suptitle("Blast radius: what a single outage would touch", x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "blast_radius.png"))
    plt.close(fig)


def probe(S):
    p = os.path.join(DATA, "probe_endpoints.csv")
    if not os.path.exists(p):
        return
    r = rows("probe_endpoints.csv")
    cols = ["round A", "round B", "round C", "bytes changed", "digits-masked\nchanged", "validators\n(raw bytes)"]
    fig, ax = plt.subplots(figsize=(9.2, 0.27 * len(r) + 1.4))
    ax.set_xlim(-0.5, len(cols) - 0.5)
    ax.set_ylim(len(r) - 0.5, -0.9)
    ax.grid(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_visible(False)
    ax.set_xticks([])
    ax.set_yticks(range(len(r)), [x["host"] + ("  (rendered)" if x["fetched_as"] == "RENDER" else "") for x in r], fontsize=7.5)
    ax.tick_params(axis="y", length=0)
    for j, c in enumerate(cols):
        ax.text(j, -0.75, c, ha="center", va="bottom", fontsize=7.5, color=INK)
    for i, x in enumerate(r):
        sts = (x["statuses"] or "").split("/")
        for j in range(3):
            s = sts[j] if j < len(sts) else ""
            col = OK if s.startswith("2") else (BAD if s else GRID)
            ax.add_patch(plt.Rectangle((j - 0.45, i - 0.38), 0.9, 0.76, color=col, alpha=0.85, lw=0))
            ax.text(j, i, s.replace("None", "error") or "-", ha="center", va="center", fontsize=6.8,
                    color="white" if s else INK2)
        for j, key in ((3, "raw_changes"), (4, "mask_changes")):
            v = x[key]
            lab = "n/a" if v in ("", None) else ("stable" if v == "0" else f"{v} of 2")
            col = GRID if lab == "n/a" else (OK if lab == "stable" else WARN)
            ax.add_patch(plt.Rectangle((j - 0.45, i - 0.38), 0.9, 0.76, color=col, alpha=0.85, lw=0))
            ax.text(j, i, lab, ha="center", va="center", fontsize=6.8, color=INK)
        a = x["agree_raw"]
        lab = "-" if not a else ("agreed" if a.startswith("MAJORITY_AGREE") or a.startswith("AGREE") else
                                 ("split" if "UNDETERMINED" in a or "DISAGREE" in a else a.split(" ")[0][:10].lower()))
        col = GRID if lab == "-" else (OK if lab == "agreed" else WARN)
        ax.add_patch(plt.Rectangle((5 - 0.45, i - 0.38), 0.9, 0.76, color=col, alpha=0.85, lw=0))
        ax.text(5, i, lab, ha="center", va="center", fontsize=6.8, color=INK)
    fig.suptitle("Live probe from a studionet contract: status per round, whether the body changed between rounds,\n"
                 "and whether validators fetching at the same moment got the same bytes", x=0.01, ha="left", fontsize=10, color=INK)
    fig.savefig(os.path.join(OUT, "probe_matrix.png"))
    plt.close(fig)


def volatility(S):
    pts = S.get("volatility_points") or []
    if len(pts) < 4:
        return
    fig, ax = plt.subplots(figsize=(8.2, 5.0))
    groups = {}
    for p in pts:
        x = p["raw_changes"] + (0.12 if p["mask_changes"] else -0.12)
        col = C[1] if p["mask_changes"] else C[0]
        ax.scatter([x], [p["trouble_pct"]], s=max(30, min(260, p["n"] / 2)), color=col, edgecolor="white", lw=1.5, zorder=3)
        groups.setdefault((round(x, 2), round(p["trouble_pct"] / 3)), []).append(p)
    placed = []
    for (x, _), g in sorted(groups.items(), key=lambda kv: -max(p["trouble_pct"] for p in kv[1])):
        y = max(p["trouble_pct"] for p in g)
        if not (y >= 40 or y <= 5 or x > 0.5 or max(p["n"] for p in g) >= 300):
            continue       # the crowd at 20-30% on stable endpoints stays unlabelled; every point is in the CSV
        names = [p["host"] for p in sorted(g, key=lambda p: -p["n"])]
        lab = names[0] if len(names) == 1 else f"{names[0]} + {len(names) - 1} more"
        dy = 2
        while any(abs(px - x) < 0.1 and abs(py - (y + dy / 8)) < 2.2 for px, py in placed):
            dy -= 9                                   # push a crowded label down, in points
        placed.append((x, y + dy / 8))
        left = 1.5 < x < 2.0          # blue points in the right column: label to the left, away from the orange ones
        ax.annotate(lab, (x, y), xytext=(-8 if left else 8, dy), textcoords="offset points", fontsize=7, color=INK2,
                    ha="right" if left else "left")
    ax.set_xticks([0, 1, 2], ["0 of 2", "1 of 2", "2 of 2"])
    ax.set_xlim(-0.5, 3.2)
    ax.set_xlabel("probe: rounds in which the raw body changed (blue: only bytes; orange: also after masking digits)")
    ax.xaxis.label.set_size(8)
    ax.set_ylabel("observed transactions with consensus trouble (%)")
    rho = S.get("spearman_raw_vs_trouble")
    sub = f"Spearman rho = {rho[0]:.2f} (permutation p = {rho[1]:.2f}), {len(pts)} probed hosts with 10+ observed transactions" if rho else ""
    fig.suptitle("Does a volatile endpoint mean more consensus trouble?", x=0.01, ha="left", fontsize=11, color=INK)
    ax.set_title(sub + "; dot size = transactions", fontsize=8, color=INK2, loc="left")
    fig.savefig(os.path.join(OUT, "volatility_vs_trouble.png"))
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    S = json.load(open(os.path.join(DATA, "summary.json")))
    concentration(S)
    url_origins(S)
    trouble(S)
    blast(S)
    probe(S)
    volatility(S)
    print("charts ->", OUT)


if __name__ == "__main__":
    main()
