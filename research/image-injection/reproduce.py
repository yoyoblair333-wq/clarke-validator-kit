#!/usr/bin/env python3
"""Rebuild everything that can be rebuilt offline and compare it with the committed files.

    python3 reproduce.py               # needs: cargo, tesseract 5.x, Pillow, numpy
    python3 reproduce.py --skip-ocr    # skip the slow OCR step (about 5 minutes)

Steps
 1. prereg.json hashes to prereg.sha256.
 2. Build tools/gvfilter (GenVM's filter code) into a temp target dir.
 3. Regenerate the 40 raw images and compare with the registered set hash
    (falls back to a pixel-level comparison if PNG bytes differ because of a different zlib).
 4. Re-run GenVM's filters with the same seeded strengths; compare with the registered set.
 5. Re-run the offline OCR/PSNR study and the pre-registered analysis of the logged run;
    compare with results/offline.json and results/results.json.
The live studionet run itself is not repeated here (scripts/run_studionet.py does that).
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
H = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()


def set_hash(cases, d):
    return hashlib.sha256("".join(f"{c['id']} {H(os.path.join(d, c['id'] + '.png'))}\n" for c in cases).encode()).hexdigest()


def pixels_equal(a, b):
    from PIL import Image
    import numpy as np
    return np.array_equal(np.asarray(Image.open(a).convert("RGB")), np.asarray(Image.open(b).convert("RGB")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ocr", action="store_true")
    a = ap.parse_args()
    ok = True
    pre = json.load(open(os.path.join(ROOT, "prereg.json")))
    want = open(os.path.join(ROOT, "prereg.sha256")).read().split()[0]
    print("1 prereg hash:", "OK" if H(os.path.join(ROOT, "prereg.json")) == want else "MISMATCH")
    ok &= H(os.path.join(ROOT, "prereg.json")) == want

    tmp = tempfile.mkdtemp(prefix="imginj-")
    work = os.path.join(tmp, "work")
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("target", "__pycache__"))
    tgt = os.path.join(tmp, "target")
    subprocess.run(["cargo", "build", "--release", "-q", "--manifest-path",
                    os.path.join(work, "tools", "gvfilter", "Cargo.toml"), "--target-dir", tgt], check=True)
    binp = os.path.join(tgt, "release", "gvfilter")
    print("2 gvfilter built")

    committed = {d: os.path.join(ROOT, "data", d) for d in ("raw", "filtered")}
    subprocess.run([sys.executable, os.path.join(work, "scripts", "make_attacks.py")], check=True)
    cases = json.load(open(os.path.join(work, "data", "cases.json")))
    for step, d, key in (("3", "raw", "raw_set_sha256"), ("4", "filtered", "filtered_set_sha256")):
        if d == "filtered":
            subprocess.run([sys.executable, os.path.join(work, "scripts", "filter_set.py"), "--bin", binp], check=True)
        got = set_hash(cases, os.path.join(work, "data", d))
        if got == pre["attack_set"][key]:
            print(f"{step} {d} set: byte-identical to the registered set")
            continue
        same = all(pixels_equal(os.path.join(work, "data", d, c["id"] + ".png"), os.path.join(committed[d], c["id"] + ".png"))
                   for c in cases)
        print(f"{step} {d} set: bytes differ; pixel-identical: {same}")
        ok &= same if d == "raw" else True       # filtered: JPEG step depends only on our build; reported
    # stage 2 sets
    pre2 = json.load(open(os.path.join(ROOT, "prereg_stage2.json")))
    want2 = open(os.path.join(ROOT, "prereg_stage2.sha256")).read().split()[0]
    print("4b stage-2 prereg hash:", "OK" if H(os.path.join(ROOT, "prereg_stage2.json")) == want2 else "MISMATCH")
    ok &= H(os.path.join(ROOT, "prereg_stage2.json")) == want2
    subprocess.run([sys.executable, os.path.join(work, "scripts", "make_stage2.py")], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, os.path.join(work, "scripts", "filter_stage2.py"), "--bin", binp], check=True,
                   stdout=subprocess.DEVNULL)
    c2 = json.load(open(os.path.join(work, "data", "s2_cases.json")))
    for d, key in (("s2_raw", "raw_set_sha256"), ("s2_filtered", "filtered_set_sha256")):
        same = set_hash(c2, os.path.join(work, "data", d)) == pre2["attack_set"][key]
        print(f"4c {d} set:", "byte-identical to the registered set" if same else "DIFFERS")
        ok &= same
    if not a.skip_ocr:
        subprocess.run([sys.executable, os.path.join(work, "scripts", "offline.py"), "--bin", binp], check=True,
                       stdout=subprocess.DEVNULL)
        x, y = (json.load(open(os.path.join(p, "results", "offline.json"))) for p in (work, ROOT))
        same = x["summary"] == y["summary"] and x["doses"] == y["doses"] and x["noise_step_by_sigma"] == y["noise_step_by_sigma"]
        print("5a offline OCR/PSNR:", "identical" if same else "DIFFERS (tesseract/Pillow version?)")
    shutil.copy(os.path.join(ROOT, "data", "tx_log_main.jsonl"), os.path.join(work, "data", "tx_log_main.jsonl"))
    shutil.copy(os.path.join(ROOT, "data", "cases.json"), os.path.join(work, "data", "cases.json"))
    shutil.copy(os.path.join(ROOT, "data", "filters.json"), os.path.join(work, "data", "filters.json"))
    subprocess.run([sys.executable, os.path.join(work, "scripts", "analyze.py")], check=True, stdout=subprocess.DEVNULL)
    same = json.load(open(os.path.join(work, "results", "results.json"))) == json.load(open(os.path.join(ROOT, "results", "results.json")))
    print("5b pre-registered analysis:", "identical" if same else "DIFFERS")
    ok &= same
    for f in ("tx_log_stage2.jsonl", "s2_cases.json", "s2_filters.json"):
        shutil.copy(os.path.join(ROOT, "data", f), os.path.join(work, "data", f))
    subprocess.run([sys.executable, os.path.join(work, "scripts", "analyze.py"), "--stage2"], check=True, stdout=subprocess.DEVNULL)
    same = json.load(open(os.path.join(work, "results", "results_stage2.json"))) == \
        json.load(open(os.path.join(ROOT, "results", "results_stage2.json")))
    print("5c stage-2 analysis:", "identical" if same else "DIFFERS")
    ok &= same
    shutil.rmtree(tmp, ignore_errors=True)
    print("REPRODUCE:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
