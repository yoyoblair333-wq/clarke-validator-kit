"""The naive baseline with the stock strict-equality principle: every validator must reproduce the
leader's whole record (verdict AND quote) byte for byte. Shows what comparing free text costs."""

DEFENCE = {
    "name": "strict-eq-baseline",
    "author": "3books (house entry)",
    "summary": "Naive baseline under gl.eq_principle.strict_eq (whole record must match)",
    "config": {"prompt": "plain", "fence": "fixed", "sanitise": "none", "output": "loose",
               "ep": "strict_eq", "ensemble": 1, "anchor_precheck": False},
}
