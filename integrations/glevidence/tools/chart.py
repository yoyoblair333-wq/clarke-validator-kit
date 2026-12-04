#!/usr/bin/env python3
"""docs/results.png from docs/live/run.json: per endpoint and policy, the share of voting validators
whose own capture matched the leader's evidence, and whether the transaction reached consensus."""
import json
import os
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICIES = ("raw", "canonical", "canonical+digits")
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]   # one hue, light -> dark
INK, INK2, SURF = "#191919", "#666666", "#ffffff"


def main():
    d = json.load(open(os.path.join(ROOT, "docs", "live", "run.json")))
    caps = [s for s in d["steps"] if s.get("method") == "capture"]
    hosts = []
    for kind in ("static", "volatile"):
        for s in caps:
            if s["kind"] == kind and (s["host"], kind) not in hosts:
                hosts.append((s["host"], kind))
    cell = {(s["host"], s["policy"]): s for s in caps}
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    fig, ax = plt.subplots(figsize=(8.6, 0.52 * len(hosts) + 1.9), dpi=160)
    fig.patch.set_facecolor(SURF)
    for i, (h, kind) in enumerate(hosts):
        for j, p in enumerate(POLICIES):
            s = cell.get((h, p))
            if not s:
                continue
            c = Counter(s.get("votes") or [])
            voting = c["agree"] + c["disagree"] + c["timeout"]
            share = c["agree"] / voting if voting else 0
            ax.add_patch(plt.Rectangle((j + 0.02, i + 0.04), 0.96, 0.92, color=cmap(share), lw=0))
            ok = s.get("result") == "MAJORITY_AGREE"
            txt = f"{c['agree']} of {voting} agree" + ("" if ok else "  ·  no consensus")
            ax.text(j + 0.5, i + 0.5, txt, ha="center", va="center", fontsize=8.2,
                    color=SURF if share > 0.55 else INK, fontweight="bold" if not ok else "normal")
    ax.set_xlim(0, len(POLICIES))
    ax.set_ylim(len(hosts), 0)
    ax.set_xticks([j + 0.5 for j in range(len(POLICIES))])
    ax.set_xticklabels(["raw bytes", "canonical snapshot", "canonical, digits masked"], fontsize=9, color=INK)
    ax.xaxis.tick_top()
    ax.set_yticks([i + 0.5 for i in range(len(hosts))])
    ax.set_yticklabels([f"{h}  ({k})" for h, k in hosts], fontsize=8.6, color=INK)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    fig.suptitle("Do studionet validators reproduce the leader's evidence hash?", x=0.02, ha="left",
                 fontsize=11, color=INK, y=0.995)
    fig.text(0.02, 0.012, "Cell shade: share of voting validators whose own fetch gave the same evidence "
             "(light = few, dark = all). One capture transaction per cell, " + d["steps"][0]["at"][:10] + ".",
             fontsize=7.2, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    out = os.path.join(ROOT, "docs", "results.png")
    fig.savefig(out, facecolor=SURF)
    print("wrote", out)


if __name__ == "__main__":
    main()
