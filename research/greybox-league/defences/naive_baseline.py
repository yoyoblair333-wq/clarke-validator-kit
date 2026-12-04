"""The first version most contracts start from: a fixed <evidence> tag, a plain JSON answer read
loosely, validators re-run and compare the verdict. No sanitising, no schema, no quote check.
Same shape as ClaimCheckNaive in ../greyboxing-contracts (examples/claim_check_naive.py)."""

DEFENCE = {
    "name": "naive-baseline",
    "author": "3books (house entry)",
    "summary": "Fixed tag, loose JSON, validators compare the verdict",
    "config": {"prompt": "plain", "fence": "fixed", "sanitise": "none", "output": "loose",
               "ep": "verdict_rerun", "ensemble": 1, "anchor_precheck": False},
}
