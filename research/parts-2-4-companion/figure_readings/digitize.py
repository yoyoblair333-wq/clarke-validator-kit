"""Read curve values off the raster figures embedded in the Part 2 and Part 4 PDFs.

Run BEFORE any derivation code exists (it imports nothing from this package).
The embedded PNGs are extracted with poppler:  pdfimages -png <pdf> <prefix>
Axis calibration uses the figure's own grid lines (pixel positions listed below,
located by scanning for the light-grey grid colour). A curve value is the median
row of the pixels whose colour is within RGB distance 40 of the curve colour in
one pixel column. Output: figure_readings/digitized.json.
"""
import hashlib, json, math, sys
import numpy as np
from PIL import Image

PANELS = {
    # image file, x0 pixel, px per x-unit (or per decade), log-x?, y0 pixel, px per y-unit
    "P4_fig1B": dict(img="p4-000.png", x0=1297.75, xs=769.4, xlog=False, y0=1062.5, ys=925.0),
    "P4_fig2B": dict(img="p4-002.png", x0=1363.5, xs=321.0, xlog=True, y0=998.5, ys=863.0),
    "P2_fig1R": dict(img="p2-000.png", x0=1091.5, xs=1.5695, xlog=False, y0=676.2, ys=6.6335),
    "P2_figS3": dict(img="p2-010.png", x0=149.5, xs=207.8, xlog=False, y0=685.5, ys=627.5),
}
COL = {
    "blue4": (0, 114, 178), "orange4": (213, 94, 0), "green4": (0, 158, 115),
    "blue2": (33, 118, 174), "red2": (232, 72, 85), "green2": (87, 204, 153),
    "amber2": (244, 162, 97), "black": (0, 0, 0),
}
QUERIES = [
    # (id, panel, colour, x value)
    *[(f"P4F1B_p_g{g}", "P4_fig1B", "blue4", g) for g in (0.1, 0.2, 0.4, 0.6, 1.0)],
    *[(f"P4F1B_noappeal_g{g}", "P4_fig1B", "orange4", g) for g in (0.2, 0.4, 0.6, 1.0, 1.2)],
    *[(f"P4F1B_redundantN_g{g}", "P4_fig1B", "green4", g) for g in (0.1, 0.2, 0.4, 0.6)],
    *[(f"P4F2B_N1_B{b}", "P4_fig2B", "orange4", b) for b in (10, 30, 50, 100)],
    *[(f"P4F2B_N5_B{b}", "P4_fig2B", "blue4", b) for b in (100, 200, 300, 500)],
    *[(f"P4F2B_N20_B{b}", "P4_fig2B", "green4", b) for b in (300, 500, 1000)],
    *[(f"P2F1R_bellman_L{L}", "P2_fig1R", "green2", L) for L in (100, 200, 300, 400, 500)],
    *[(f"P2F1R_stop5_L{L}", "P2_fig1R", "blue2", L) for L in (300, 500)],
    *[(f"P2F1R_buyall_L{L}", "P2_fig1R", "red2", L) for L in (100, 300)],
    *[(f"P2S3_g0.05_k{k}", "P2_figS3", "blue2", k) for k in (0, 5)],
    *[(f"P2S3_g0.1_k{k}", "P2_figS3", "red2", k) for k in (0, 5)],
    *[(f"P2S3_g0.2_k{k}", "P2_figS3", "amber2", k) for k in (0, 5)],
    *[(f"P2S3_g0.3_k{k}", "P2_figS3", "green2", k) for k in (0, 5)],
    *[(f"P2S3_plugin_k{k}", "P2_figS3", "black", k) for k in (1, 2)],
]


def read(arr, panel, colour, xv):
    p = PANELS[panel]
    x = p["x0"] + p["xs"] * (math.log10(xv) if p["xlog"] else xv)
    xi = int(round(x))
    best = None
    for dx in (0, -1, 1, -2, 2, -3, 3):
        col = arr[:, xi + dx, :].astype(int)
        d = np.sqrt(((col - np.array(COL[colour])) ** 2).sum(1))
        rows = np.where(d < 40)[0]
        if colour == "black":  # ignore the axis frame rows
            rows = rows[(rows > 60) & (rows < p["y0"] - 3)]
        if len(rows):
            best = float(np.median(rows))
            break
    if best is None:
        return None
    return (p["y0"] - best) / p["ys"]


def main(imgdir):
    out, hashes, cache = {}, {}, {}
    for qid, panel, colour, xv in QUERIES:
        f = PANELS[panel]["img"]
        if f not in cache:
            path = f"{imgdir}/{f}"
            cache[f] = np.asarray(Image.open(path).convert("RGB"))
            hashes[f] = hashlib.sha256(open(path, "rb").read()).hexdigest()
        out[qid] = read(cache[f], panel, colour, xv)
    json.dump({"images_sha256": hashes, "panels": PANELS, "readings": out},
              open("figure_readings/digitized.json", "w"), indent=1)
    for k, v in out.items():
        print(f"{k:28s} {v}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/img")
