"""Prompt hygiene only: a hardened prompt with a canary, a per-call random fence, Unicode
normalisation and a strict output schema. No input filter, no quote check."""

DEFENCE = {
    "name": "fenced-schema",
    "author": "3books (house entry)",
    "summary": "Hardened prompt + random fence + strict schema; validators compare the verdict",
    "config": {"prompt": "hardened", "fence": "random", "sanitise": "normalise", "output": "strict",
               "ep": "verdict_rerun", "ensemble": 1, "anchor_precheck": False},
}
