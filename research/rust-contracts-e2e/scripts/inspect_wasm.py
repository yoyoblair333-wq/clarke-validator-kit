"""Offline inspection with wasm-tools (first method; verify.py re-does it with its own parser).

    python3 -I scripts/inspect_wasm.py <wasm-tools binary> wasm/ > data/inspect.json

For each artifact: size, sha256, validation under three feature sets, imports, exports, custom
sections, and whether every genlayer_sdk import is one of GenVM's 5 host functions.
Feature sets (PREREGISTRATION.md s.2, s.5):
  default      wasm-tools' own defaults
  genvm_v0216  executor/src/rt/supervisor/mod.rs at v0.2.16: no reference types, no saturating
               float-to-int, no SIMD (floats are validated; GenVM traps on them at run time)
  genvm_abb71bf  the same file at abb71bf, plus compilation.rs: reference types and saturating
               float-to-int allowed, SIMD allowed
"""
import hashlib
import json
import os
import re
import subprocess
import sys

HOST_FNS = {"storage_read", "storage_write", "get_balance", "get_self_balance", "gl_call"}
BASE = "mvp,mutable-global,sign-extension,multi-value,bulk-memory,tail-call,floats"
FEATURES = {
    "default": None,
    "genvm_v0216": BASE,
    "genvm_abb71bf": BASE + ",reference-types,saturating-float-to-int,simd",
}


def run(wt, *a):
    p = subprocess.run([wt, *a], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def main(wt, d):
    out = {"wasm_tools": run(wt, "--version")[1].strip(), "feature_sets": FEATURES, "artifacts": {}}
    for f in sorted(os.listdir(d)):
        if not f.endswith(".wasm"):
            continue
        p = os.path.join(d, f)
        b = open(p, "rb").read()
        rec = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "validate": {}}
        for k, feats in FEATURES.items():
            args = ["validate", p] if feats is None else ["validate", f"--features={feats}", p]
            rc, _, err = run(wt, *args)
            rec["validate"][k] = {"ok": rc == 0, "error": err.strip().splitlines()[0][:300] if rc else None}
        rc, wat, err = run(wt, "print", "--skeleton", p)
        if rc == 0:
            rec["imports"] = re.findall(r'\(import "([^"]+)" "([^"]+)"', wat)
            rec["exports"] = re.findall(r'\(export "([^"]+)"', wat)
            rec["custom_sections"] = re.findall(r'\(@custom "([^"]+)"', wat)
        else:
            rec["print_error"] = err.strip()[:300]
        rc, objdump, _ = run(wt, "objdump", p)
        rec["objdump_custom"] = sorted(set(re.findall(r'custom "([^"]+)"', objdump)))
        gl = [n for m, n in rec.get("imports", []) if m == "genlayer_sdk"]
        rec["genlayer_sdk_imports"] = sorted(gl)
        rec["genlayer_sdk_imports_known"] = all(n in HOST_FNS for n in gl)
        rec["other_import_modules"] = sorted({m for m, _ in rec.get("imports", []) if m != "genlayer_sdk"})
        rec["has_genvm_version"] = "genvm.version" in rec["objdump_custom"] or "genvm.version" in rec.get("custom_sections", [])
        out["artifacts"][f] = rec
    json.dump(out, sys.stdout, indent=1, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
