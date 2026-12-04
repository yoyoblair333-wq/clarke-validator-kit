#!/usr/bin/env python3
"""One extra studionet transaction: file the undisputed good response (S1) at RefundCourt too, and
run verdict-relay's unchanged `check` against it while it is ACCEPTED and again once FINALIZED.
The main run filed all cases before relaying, so every case was already FINALIZED when its relayers
looked; this probe records the relayer refusing to sign at ACCEPTED, live."""
import base64
import json
import os
import pathlib
import subprocess
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
GLC = os.environ["GL_CONTRACT"]
GLPY = os.environ.get("GL_PYTHON", "/tmp/glv/bin/python")
run = json.loads((ROOT / "docs" / "live" / "run.json").read_text())
sc = run["scenarios"]["S1_good"]
x = json.loads((ROOT / "data" / "outputs" / "x402" / "S1_good.json").read_text())
spec = (ROOT / "data" / "outputs" / "spec.served.json").read_bytes()
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
    json.dump({"payment_id": sc["payment_id"], "request_hex": base64.b64decode(x["request_b64"]).hex(),
               "response_hex": base64.b64decode(x["response_b64"]).hex(), "spec_hex": spec.hex(),
               "note": "Filed by the seller to show the good response meets the spec."}, f)
p = subprocess.run([GLPY, str(ROOT / "scripts" / "glside.py"), "judge", f"judge:S1_good:{sc['payment_id'][:16]}", GLC, f.name],
                   capture_output=True, text=True, check=True)
tx = json.loads(p.stdout.strip().splitlines()[-1])["tx"]
out = {"scenario": "S1_good", "gl_tx": tx, "checks": []}
for _ in range(40):
    r = subprocess.run(["node", "--import", str(ROOT / "scripts" / "ua-preload.mjs"), "src/cli.ts", "check", "--network", "studionet",
                        "--contract", GLC, "--method", "judge", "--tx", tx], cwd=ROOT.parent / "verdict-relay" / "relayer",
                       capture_output=True, text=True, timeout=300)
    j = json.loads(r.stdout) if r.stdout.strip() else {}
    out["checks"].append({"at": time.strftime("%H:%M:%SZ", time.gmtime()), "exit": r.returncode, "state": j.get("state"),
                          "status": j.get("status"), "reason": j.get("reason"),
                          "result": (j.get("attestation") or {}).get("resultText")})
    print(out["checks"][-1], flush=True)
    if j.get("state") == "final":
        break
    time.sleep(6)
subprocess.run([GLPY, str(ROOT / "scripts" / "glside.py"), "raw", tx], capture_output=True, text=True)
(ROOT / "docs" / "live" / "accepted_probe.json").write_text(json.dumps(out, indent=1) + "\n")
