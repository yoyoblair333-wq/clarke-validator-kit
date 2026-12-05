#!/usr/bin/env python3
"""Build contracts/pq_committee_vrf.py from scripts/contract_template.py by pasting the CORE block of
pqvrf/core.py verbatim (so the contract's verifier is byte-identical to the tested reference)."""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
core = open(os.path.join(ROOT, "pqvrf", "core.py")).read()
blk = core[core.index("# --- BEGIN PQVRF CORE"):core.index("# --- END PQVRF CORE ---") + len("# --- END PQVRF CORE ---")]
tpl = open(os.path.join(ROOT, "scripts", "contract_template.py")).read()
out = tpl.replace("@@CORE@@", blk)
open(os.path.join(ROOT, "contracts", "pq_committee_vrf.py"), "w").write(out)
print("contracts/pq_committee_vrf.py", len(out), "bytes")
