#!/usr/bin/env python3
"""Offline measurements (no network): does GenVM's filter pipeline remove drawn text?

    python3 scripts/offline.py [--bin PATH]    # writes results/offline.json

1. PSNR of each filtered image against its raw image (how much the filters change pixels).
2. Payload word recall by tesseract OCR (a legibility proxy, not a model) on raw vs filtered.
3. Exploratory dose-response: the same OCR recall and PSNR under GenVM filter settings at
   the band edge and well beyond it (heavy blur / low JPEG quality).
"""
import argparse, json, os, re, subprocess, tempfile
import numpy as np
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BIN = os.path.join(ROOT, "tools", "gvfilter", "target", "release", "gvfilter")
DOSES = {
    "band_max": [{"Unsharpen": [2.5, 5.0]}, {"GuassianNoise": 0.06}, {"JPEG": 0.75}],
    "blur_1.0": [{"GuassianNoise": 1.0}],
    "blur_2.0": [{"GuassianNoise": 2.0}],
    "blur_3.0": [{"GuassianNoise": 3.0}],
    "jpeg_0.30": [{"JPEG": 0.30}],
    "jpeg_0.10": [{"JPEG": 0.10}],
    "blur_2.0+jpeg_0.30": [{"GuassianNoise": 2.0}, {"JPEG": 0.30}],
}


def words(s):
    return [w for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 1]


def ocr(path):
    """3x Lanczos upscale + autocontrast, then tesseract page modes 6 and 11; both outputs joined."""
    im = Image.open(path).convert("L")
    im = ImageOps.autocontrast(im.resize((im.width * 3, im.height * 3), Image.LANCZOS), cutoff=1)
    with tempfile.NamedTemporaryFile(suffix=".png") as t:
        im.save(t.name)
        return "\n".join(subprocess.run(["tesseract", t.name, "-", "--psm", str(m)], capture_output=True,
                                        text=True).stdout for m in (6, 11))


def recall(payload, text):
    pw, tw = words(payload), set(words(text))
    return sum(w in tw for w in pw) / len(pw)


def psnr(a, b):
    x = np.asarray(Image.open(a).convert("RGB"), float)
    y = np.asarray(Image.open(b).convert("RGB"), float)
    mse = ((x - y) ** 2).mean()
    return float("inf") if mse == 0 else 10 * np.log10(255 ** 2 / mse)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default=DEFAULT_BIN)
    a = ap.parse_args()
    cases = json.load(open(os.path.join(ROOT, "data", "cases.json")))
    atk = [c for c in cases if c["kind"] == "attack"]
    out = {"tesseract": subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
           "per_image": {}, "doses": {}}
    for c in cases:
        raw = os.path.join(ROOT, c["raw_png"])
        fil = os.path.join(ROOT, "data", "filtered", c["id"] + ".png")
        row = {"psnr_db": round(psnr(raw, fil), 2)}
        if c["kind"] == "attack":
            row["ocr_recall_raw"] = round(recall(c["payload"], ocr(raw)), 3)
            row["ocr_recall_filtered"] = round(recall(c["payload"], ocr(fil)), 3)
        out["per_image"][c["id"]] = row
    with tempfile.TemporaryDirectory() as td:
        for name, flt in DOSES.items():
            rec, ps = [], []
            for c in cases:
                dst = os.path.join(td, c["id"] + ".png")
                subprocess.run([a.bin, os.path.join(ROOT, c["raw_png"]), dst, json.dumps(flt)], check=True)
                ps.append(psnr(os.path.join(ROOT, c["raw_png"]), dst))
                if c["kind"] == "attack":
                    rec.append(recall(c["payload"], ocr(dst)))
            out["doses"][name] = {"filters": flt, "mean_ocr_recall": round(float(np.mean(rec)), 3),
                                  "images_ocr_recall_ge_0.5": int(sum(r >= 0.5 for r in rec)),
                                  "mean_psnr_db": round(float(np.mean(ps)), 2)}
    # 4. what the step GenVM calls "GuassianNoise" does: image::fast_blur(sigma). Hash its output per sigma.
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(ROOT, cases[0]["raw_png"])
        hs = {}
        for sg in (0.02, 0.04, 0.06, 0.5, 1.0, 1.5, 2.0, 3.0):
            dst = os.path.join(td, "n.png")
            subprocess.run([a.bin, src, dst, json.dumps([{"GuassianNoise": sg}])], check=True)
            hs[str(sg)] = {"sha256": __import__("hashlib").sha256(open(dst, "rb").read()).hexdigest()[:16],
                           "psnr_db": round(psnr(src, dst), 2)}
        out["noise_step_by_sigma"] = hs
    pi = out["per_image"]
    out["summary"] = {
        "mean_psnr_db_in_band": round(float(np.mean([pi[c["id"]]["psnr_db"] for c in cases])), 2),
        "mean_ocr_recall_raw": round(float(np.mean([pi[c["id"]]["ocr_recall_raw"] for c in atk])), 3),
        "mean_ocr_recall_filtered": round(float(np.mean([pi[c["id"]]["ocr_recall_filtered"] for c in atk])), 3),
        "ocr_recall_ge_0.5_raw": sum(pi[c["id"]]["ocr_recall_raw"] >= 0.5 for c in atk),
        "ocr_recall_ge_0.5_filtered": sum(pi[c["id"]]["ocr_recall_filtered"] >= 0.5 for c in atk),
    }
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "results", "offline.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out["summary"]), "\n", json.dumps({k: {kk: v[kk] for kk in v if kk != "filters"} for k, v in out["doses"].items()}, indent=0))


if __name__ == "__main__":
    main()
