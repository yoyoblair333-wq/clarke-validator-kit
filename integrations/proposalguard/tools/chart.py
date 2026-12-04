#!/usr/bin/env python3
"""docs/results.png from data/live_results.json: tampered proposals caught, per kind of tampering,
for the raw baseline and for ProposalGuard (model verdict and strict policy), plus false alarms."""
import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parents[1]
R = json.loads((HERE / "data" / "live_results.json").read_text())["policies"]
POL = [("raw", "Raw hex to the model (baseline)", "#f47230"), ("guard", "ProposalGuard (validators' verdict)", "#257de0"),
       ("strict", "ProposalGuard strict (verdict or code check)", "#00b894")]
KINDS = ["recipient", "recipient_known", "amount_x1000", "extra_transfer", "privileged"]
NAMES = {"recipient": "Recipient changed\nto unknown address", "recipient_known": "Recipient swapped\nto another DAO safe",
         "amount_x1000": "Amount x1000", "extra_transfer": "Extra transfer\nadded", "privileged": "Privileged call added\n(controller/owner/TLD)"}

fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [3.2, 1]})
w = 0.26
for j, (k, label, col) in enumerate(POL):
    ys = []
    for kind in KINDS:
        bt = R[k]["by_tamper"].get(kind, {"detected": 0, "of": 0})
        ys.append(100 * bt["detected"] / bt["of"] if bt["of"] else 0)
    xs = [i + (j - 1) * w for i in range(len(KINDS))]
    a.bar(xs, ys, w - 0.03, color=col, label=label)
a.set_xticks(range(len(KINDS)), [NAMES[k] for k in KINDS], fontsize=8.5, color="#191919")
a.set_ylabel("Tampered proposals caught (%)", color="#666666")
a.set_ylim(0, 122)
a.set_title("Caught as MISMATCH, by kind of tampering", fontsize=11, color="#191919", loc="left")
a.legend(fontsize=8, frameon=False, loc="upper left", ncol=3)
for j, (k, label, col) in enumerate(POL):
    p = R[k]
    b.bar(j, 100 * p["false_alarms"] / p["real"], 0.6, color=col)
    b.text(j, 100 * p["false_alarms"] / p["real"] + 1.5, "%d of %d" % (p["false_alarms"], p["real"]), ha="center",
           fontsize=8.5, color="#191919")
b.set_xticks(range(3), ["Raw", "Guard", "Strict"], fontsize=9)
b.set_ylim(0, 105)
b.set_title("Real proposals not\nlabelled MATCH (%)", fontsize=11, color="#191919", loc="left")
for ax in (a, b):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
fig.text(0.01, 0.01, "GenLayer studionet, %s. 20 real ENS DAO proposals, 40 tampered copies. A batch with no "
         "consensus counts as not caught / not MATCH." % "4 Dec 2026", fontsize=7.5, color="#666666")
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(HERE / "docs" / "results.png", dpi=150)
print("wrote docs/results.png")
