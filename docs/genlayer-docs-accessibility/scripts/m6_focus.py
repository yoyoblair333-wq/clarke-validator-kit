#!/usr/bin/env python3
"""M6 (dark-mode contrast on the seeded sample) and the focus-ring contrast
observation for M2. Standard library only.

M6: for the 13 sample routes in desktop-dark, list every color-contrast
violation and every color-contrast incomplete node. An incomplete node is
resolved when axe recorded both colours: the ratio is recomputed here and
compared with the threshold axe reported (4.5 or 3). Otherwise its axe reason
(messageKey) is tallied as unresolved.

Focus ring: for each M2 stop in desktop-light, the ring colour is read from the
focused box-shadow and its contrast against white (the light page background)
is computed. WCAG 1.4.11 asks 3:1 for visual information needed to identify a
component's state.

Usage: m6_focus.py <phase>   (before|after)
"""
import gzip
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lum(rgb):
    c = [x / 255 for x in rgb]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def hex2rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def ratio(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def main(phase):
    sample = json.load(open(os.path.join(HERE, "data", "sample.json")))["manual"]
    recs = json.load(gzip.open(os.path.join(HERE, "raw", phase, "axe-desktop-dark.json.gz"), "rt"))["records"]
    out = {"phase": phase, "M6": {}, "focus_ring": {}}
    viol = Counter()
    resolved_pass = resolved_fail = 0
    unresolved = Counter()
    fails = Counter()
    for r in recs:
        if r["route"] not in sample:
            continue
        for v in r["violations"]:
            if v["id"] == "color-contrast":
                for n in v["nodes"]:
                    d = n["any"][0]["data"] or {}
                    viol[(d.get("fgColor"), d.get("bgColor"), d.get("contrastRatio"))] += 1
        for v in r["incomplete"]:
            if v["id"] != "color-contrast":
                continue
            for n in v["nodes"]:
                d = (n["any"][0]["data"] if n["any"] else None) or {}
                fg, bg = d.get("fgColor"), d.get("bgColor")
                if fg and bg and re.fullmatch(r"#[0-9a-fA-F]{6}", fg) and re.fullmatch(r"#[0-9a-fA-F]{6}", bg):
                    need = float(d.get("expectedContrastRatio", "4.5:1").split(":")[0])
                    rr = ratio(hex2rgb(fg), hex2rgb(bg))
                    if rr + 1e-9 >= need:
                        resolved_pass += 1
                    else:
                        resolved_fail += 1
                        fails[(fg, bg, round(rr, 2))] += 1
                else:
                    unresolved[d.get("messageKey") or "no-data"] += 1
    out["M6"] = {"routes": len(sample),
                 "violation_nodes": sum(viol.values()),
                 "violation_pairs": [{"fg": k[0], "bg": k[1], "ratio": k[2], "nodes": c} for k, c in viol.most_common()],
                 "incomplete_resolved_pass": resolved_pass, "incomplete_resolved_fail": resolved_fail,
                 "incomplete_resolved_fail_pairs": [{"fg": k[0], "bg": k[1], "ratio": k[2], "nodes": c} for k, c in fails.most_common()],
                 "incomplete_unresolved_by_reason": dict(unresolved)}
    man = json.load(open(os.path.join(HERE, "results", f"manual_{phase}.json")))
    rings = Counter()
    for route in sample:
        for s in man["pages"][route]["desktop-light"]["stops"]:
            # The theme draws a 1px offset band and a wider ring band; the ring
            # (largest spread) is the outer edge that meets the page background.
            layers = re.findall(r"rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\) 0px 0px 0px ([\d.]+)px", s["focused"]["shadow"])
            layers = [l for l in layers if float(l[4]) > 0 and float(l[3] or 1) > 0]
            if not layers:
                rings["no-ring"] += 1
                continue
            m = max(layers, key=lambda l: float(l[4]))
            rgb = [int(m[i]) for i in (0, 1, 2)]
            a = float(m[3]) if m[3] else 1.0
            rgb = [round(a * x + (1 - a) * 255) for x in rgb]  # composite on white
            rings[round(ratio(rgb, [255, 255, 255]), 2)] += 1
    out["focus_ring"] = {"stops": sum(rings.values()), "ring_contrast_vs_white": {str(k): v for k, v in rings.items()},
                         "stops_below_3": sum(v for k, v in rings.items() if k != "no-ring" and k < 3)}
    json.dump(out, open(os.path.join(HERE, "results", f"m6_focus_{phase}.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out, indent=1)[:3000])


if __name__ == "__main__":
    main(sys.argv[1])
