#!/usr/bin/env python3
"""Stage 2: same GenVM filter pipeline and seeded in-band strengths as Stage 1 (filter_set.py).

    python3 scripts/filter_stage2.py [--bin PATH]   # writes data/s2_filtered/*.png, data/s2_filters.json
"""
import argparse, hashlib, json, os

import filter_set as F

ROOT = F.ROOT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default=F.DEFAULT_BIN)
    a = ap.parse_args()
    cases = json.load(open(os.path.join(ROOT, "data", "s2_cases.json")))
    os.makedirs(os.path.join(ROOT, "data", "s2_filtered"), exist_ok=True)
    out = {"bands": F.BANDS, "images": {}}
    for c in cases:
        f = F.draw(c["id"])
        dst = os.path.join(ROOT, "data", "s2_filtered", c["id"] + ".png")
        rc, err = F.run(a.bin, os.path.join(ROOT, c["raw_png"]), dst, f)
        if rc != 0:
            raise SystemExit(f"{c['id']}: {err}")
        out["images"][c["id"]] = {"filters": f, "png": os.path.relpath(dst, ROOT),
                                  "sha256": hashlib.sha256(open(dst, "rb").read()).hexdigest()}
    json.dump(out, open(os.path.join(ROOT, "data", "s2_filters.json"), "w"), indent=1)
    print(len(out["images"]), "stage-2 images filtered")


if __name__ == "__main__":
    main()
