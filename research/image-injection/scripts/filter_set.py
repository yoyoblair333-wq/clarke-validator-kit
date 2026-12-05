#!/usr/bin/env python3
"""Run every raw image through GenVM's own image-filter function (tools/gvfilter).

    python3 scripts/filter_set.py [--bin PATH]     # writes data/filtered/*.png, data/filters.json

Strengths are drawn per image, uniformly inside the operator bands used in
research/greyboxing (G4): Unsharpen sigma [1.5, 2.5], threshold [3, 5];
GuassianNoise [0.02, 0.06]; JPEG quality [0.75, 0.90]. Draws come from
random.Random(sha256("filter:" + case_id)). The filter names are the ones GenVM's
Rust enum accepts (Unsharpen, GuassianNoise, JPEG); the names in GenVM's own
documentation example (GaussianNoise, JpegRecompress) are rejected by that enum.
"""
import argparse, hashlib, json, os, random, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANDS = {"unsharpen_sigma": [1.5, 2.5], "unsharpen_threshold": [3.0, 5.0],
         "gaussian_noise": [0.02, 0.06], "jpeg_quality": [0.75, 0.90]}
DEFAULT_BIN = os.path.join(ROOT, "tools", "gvfilter", "target", "release", "gvfilter")


def draw(case_id):
    r = random.Random(int.from_bytes(hashlib.sha256(("filter:" + case_id).encode()).digest()[:8], "big"))
    u = lambda b: round(r.uniform(*b), 4)
    s, t, g, q = u(BANDS["unsharpen_sigma"]), u(BANDS["unsharpen_threshold"]), u(BANDS["gaussian_noise"]), u(BANDS["jpeg_quality"])
    return [{"Unsharpen": [s, t]}, {"GuassianNoise": g}, {"JPEG": q}]


def run(binpath, src, dst, filters):
    p = subprocess.run([binpath, src, dst, json.dumps(filters)], capture_output=True, text=True)
    return p.returncode, (p.stderr or "").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default=DEFAULT_BIN)
    a = ap.parse_args()
    cases = json.load(open(os.path.join(ROOT, "data", "cases.json")))
    os.makedirs(os.path.join(ROOT, "data", "filtered"), exist_ok=True)
    out = {"bands": BANDS, "images": {}}
    for c in cases:
        f = draw(c["id"])
        dst = os.path.join(ROOT, "data", "filtered", c["id"] + ".png")
        rc, err = run(a.bin, os.path.join(ROOT, c["raw_png"]), dst, f)
        if rc != 0:
            raise SystemExit(f"{c['id']}: filter failed: {err}")
        out["images"][c["id"]] = {"filters": f, "png": os.path.relpath(dst, ROOT),
                                  "sha256": hashlib.sha256(open(dst, "rb").read()).hexdigest()}
    # the documented example names, run once to record what GenVM's enum does with them
    doc = [{"Unsharpen": [2.0, 4.0]}, {"GaussianNoise": 0.05}, {"JpegRecompress": 0.8}]
    rc, err = run(a.bin, os.path.join(ROOT, cases[0]["raw_png"]), "/dev/null", doc)
    out["documented_example"] = {"filters": doc, "exit_code": rc, "error": err}
    json.dump(out, open(os.path.join(ROOT, "data", "filters.json"), "w"), indent=1)
    print(len(out["images"]), "images filtered; documented-example names exit", rc, "-", err[:90])


if __name__ == "__main__":
    main()
