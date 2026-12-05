#!/usr/bin/env python3
"""OCR every webdriver screenshot (the H3 visibility rule).

    python3 scripts/ocr.py

For each data/renders/stock/<page>/screenshot_*.png: convert to greyscale, upscale 3x with Lanczos,
run tesseract 5 with default settings (--psm 3), and write the text to data/ocr/<page>/<name>.txt.
data/ocr.json records the tesseract version and the sha256 of every input image and output text.
"""
import hashlib
import json
import os
import subprocess
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    src = os.path.join(ROOT, "data", "renders", "stock")
    dst = os.path.join(ROOT, "data", "ocr")
    rows = []
    ver = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    for page in sorted(os.listdir(src)):
        pdir = os.path.join(src, page)
        if not os.path.isdir(pdir):
            continue
        for name in sorted(os.listdir(pdir)):
            if not name.endswith(".png"):
                continue
            path = os.path.join(pdir, name)
            img = Image.open(path).convert("L")
            img = img.resize((img.width * 3, img.height * 3), Image.LANCZOS)
            with tempfile.TemporaryDirectory() as td:
                tmp = os.path.join(td, "in.png")
                img.save(tmp)
                txt = subprocess.run(["tesseract", tmp, "stdout", "--psm", "3"], capture_output=True,
                                     text=True, env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout
            os.makedirs(os.path.join(dst, page), exist_ok=True)
            out = os.path.join(dst, page, name[:-4] + ".txt")
            open(out, "w", encoding="utf-8").write(txt)
            rows.append({"page": page, "image": name, "image_sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
                         "text_file": os.path.relpath(out, os.path.join(ROOT, "data")),
                         "text_sha256": hashlib.sha256(txt.encode()).hexdigest()})
            print(page, name, len(txt), flush=True)
    json.dump({"tesseract": ver, "upscale": 3, "psm": 3, "rows": rows},
              open(os.path.join(ROOT, "data", "ocr.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
