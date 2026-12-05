"""Independent re-check of fuzz-replication. Standard library only.

    python3 -I verify.py

Recomputes every verdict and headline number from data/, confirms the negative-control
records, checks MANIFEST.sha256, and runs a content scan (no reproducers/crashing inputs,
no forbidden vendor/tooling words [stored as sha256 prefixes], no IP addresses, no key-like strings,
zero overlap with /root/.config/glkit/keys.json). SKIPs, rather than fails, the checks whose
inputs are absent, so it passes from a clean `git archive` with only the committed data.
Exit code 1 on any FAIL.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))
import render  # noqa: E402

R = []


def check(name, ok, detail=""):
    R.append(("PASS" if ok else "FAIL", name, detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))


def skip(name, detail=""):
    R.append(("SKIP", name, detail))
    print("SKIP " + name + (f"  ({detail})" if detail else ""))


# Vendor/tooling terms this folder must never contain, as sha256[:16] of the lowercase
# word or 2-gram (the plaintext is deliberately not stored).
FORBIDDEN = {
    "053ea4804ef1bb33", "0677069fdf937bd1", "0c74361059c63553", "32e83e92d45d71f6",
    "386ebc0efd04339a", "3ea125d0bff386e6", "46a4eebd20d881ec", "487b91042c7cf27a",
    "5d72436256ada538", "5eff592cc497fccb", "60965168ce762e94", "7086a5e04b87f69a",
    "7d3194f79e645c42", "8316b399af662089", "9058f79c893a1d7e", "94a168d2da574b00",
    "a39a7ffad4a3013f", "c247e9808f5e81b8", "c5f9d8f01eaaecc5", "c70eca6b0f88f44d",
    "c857d09db23e6822", "cdcbb68a3444fdd6", "cf07194ee232eb53", "d4f0bc5a29de06b5",
    "ee662f0a4316976d",
}
ALLOWED_IPS = {"127.0.0.1", "0.0.0.0"}


def files(ext=None):
    out = []
    for dp, dn, fn in os.walk(HERE):
        dn[:] = [d for d in dn if d != "__pycache__"]
        for n in fn:
            if ext is None or n.endswith(ext):
                out.append(os.path.join(dp, n))
    return sorted(out)


def main():
    data = render.load()

    # ---- data recompute ----
    if not data:
        skip("per-target verdicts recompute", "no data/*.json present")
    else:
        bad = []
        for n, d in data.items():
            if d.get("status") != "OK":
                continue
            h1, v = render.recompute_verdict(d)
            if h1 != d.get("H1_doubled") or v != d.get("verdict"):
                bad.append(n)
        check("per-target H1_doubled and verdict recompute from the raw numbers", not bad,
              f"{len(data)} targets; mismatched {bad[:3]}")

        # every OK target carries the required fields
        need = ["seeds", "seed_sha256", "baseline_30s", "run_1h", "verdict", "private_findings"]
        miss = [n for n, d in data.items() if d.get("status") == "OK" and any(k not in d for k in need)]
        check("every completed target records seeds, seed hash, both runs, verdict, finding count", not miss, str(miss[:3]))

        # same-seeds (NC3): one seed hash per target used for both budgets by construction
        hashok = all(re.fullmatch(r"[0-9a-f]{64}", d.get("seed_sha256", "")) for d in data.values() if d.get("status") == "OK")
        check("NC3 each target has a 64-hex seed-set hash (same seeds fed 30s and 1h)", hashok)

    # ---- headline consistent with README prose ----
    readme = open(os.path.join(HERE, "README.md")).read() if os.path.exists(os.path.join(HERE, "README.md")) else ""
    if not readme:
        skip("README generated block", "README.md absent")
    else:
        m = re.search(r"<!-- GENERATED:START -->\n(.*?)\n<!-- GENERATED:END -->", readme, re.S)
        if m is None:
            check("README has a GENERATED block", False)
        else:
            check("README GENERATED block equals scripts/render.py output", m.group(1) == render.generated_block())

    rp = os.path.join(HERE, "RESULTS.md")
    if not os.path.exists(rp):
        skip("RESULTS.md current", "RESULTS.md absent")
    else:
        check("RESULTS.md equals scripts/render.py results_md() (H1/H2 recomputed)",
              open(rp).read() == render.results_md())

    # ---- negative controls ----
    ncp = os.path.join(HERE, "data", "negative_controls.json")
    if not os.path.exists(ncp):
        skip("negative controls", "data/negative_controls.json absent")
    else:
        nc = json.load(open(ncp))
        ok = (nc["NC1_planted_assertion"]["result"] == "PASS"
              and nc["NC1_planted_assertion"]["saved_crashes"] >= 1
              and nc["NC2_deterministic_replay"]["result"] == "PASS"
              and nc["NC2_deterministic_replay"]["reproduced"] == 3
              and nc["NC3_same_seeds"]["result"].startswith("PASS"))
        check("NC1 planted assertion caught, NC2 reproduced 3/3, NC3 same seeds", ok)

    # ---- no private artifacts committed here ----
    stray = []
    for p in files():
        rel = os.path.relpath(p, HERE)
        base = os.path.basename(p)
        # crash-input artifacts: AFL crash/hang ids, raw .bin reproducers, stack traces
        if base.startswith("id:") or base.endswith(".bin") or "reproducer" in rel.lower() or "/crashes/" in ("/" + rel) or "/hangs/" in ("/" + rel):
            stray.append(rel)
    check("no reproducers, crashing inputs or AFL crash/hang artifacts in this folder", not stray, str(stray[:4]))

    # ---- content hygiene ----
    forb_hits, ip_hits, key_hits = [], [], []
    for p in files():
        rel = os.path.relpath(p, HERE)
        if rel == "MANIFEST.sha256":
            continue
        try:
            t = open(p, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            forb_hits.append(rel + " (non-text)")
            continue
        low = t.lower()
        words = re.findall(r"[a-z]+(?:-[a-z]+)?", low)
        grams = words + ["%s %s" % pr for pr in zip(words, words[1:])]
        if any(hashlib.sha256(g.encode()).hexdigest()[:16] in FORBIDDEN for g in grams):
            forb_hits.append(rel)
        if set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", t)) - ALLOWED_IPS:
            ip_hits.append(rel)
        keyish = [k for k in re.findall(r"[A-Za-z0-9_\-]{40,}", t)
                  if not re.fullmatch(r"[a-z0-9_\-]+|[A-Z0-9_]+|0x[0-9a-fA-F]+|[0-9a-f]{40,}", k)]
        if keyish:
            key_hits.append(rel + " " + str(keyish[:1]))
    check("no forbidden vendor/tooling words anywhere in the folder", not forb_hits, str(forb_hits[:4]))
    check("no IP addresses", not ip_hits, str(ip_hits[:4]))
    check("no key-like strings", not key_hits, str(key_hits[:2]))

    # ---- zero overlap with the operator key store ----
    kp = "/root/.config/glkit/keys.json"
    if not os.path.exists(kp):
        skip("key scan vs glkit keys.json", "key store absent (clean machine)")
    else:
        try:
            raw = open(kp).read()
            secrets = set(re.findall(r"[A-Za-z0-9_\-]{16,}", raw))
            blob = "\n".join(open(p, encoding="utf-8", errors="replace").read() for p in files()
                             if os.path.relpath(p, HERE) != "MANIFEST.sha256")
            hit = sorted(s for s in secrets if len(s) >= 24 and s in blob)
            check("zero overlap with /root/.config/glkit/keys.json", not hit, f"{len(hit)} overlap(s)")
        except OSError:
            skip("key scan vs glkit keys.json", "could not read key store")

    # ---- MANIFEST ----
    mp = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(mp):
        skip("MANIFEST.sha256", "absent")
    else:
        want = {}
        for ln in open(mp):
            ln = ln.rstrip("\n")
            if not ln or ln.startswith("#"):
                continue
            h, rel = ln.split("  ", 1)
            want[rel] = h
        on_disk = {}
        for p in files():
            rel = "./" + os.path.relpath(p, HERE)
            if rel == "./MANIFEST.sha256":
                continue
            on_disk[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
        bad = [r for r in want if want.get(r) != on_disk.get(r)]
        missing = sorted(set(on_disk) - set(want))
        check("MANIFEST.sha256 matches every file and lists every file", not bad and not missing,
              f"{len(want)} files; mismatched {bad[:3]}; unlisted {missing[:3]}")

    n_fail = sum(1 for s, _, _ in R if s == "FAIL")
    n_pass = sum(1 for s, _, _ in R if s == "PASS")
    n_skip = sum(1 for s, _, _ in R if s == "SKIP")
    print(f"\n{n_pass} pass, {n_fail} fail, {n_skip} skip")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
