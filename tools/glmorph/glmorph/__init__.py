"""glmorph: metamorphic testing for GenLayer Intelligent Contracts.

A metamorphic relation changes an input in a way that should not change the answer (more spaces,
the same list in another order, "shall" for "must", 1,000 for 1000, Markdown for plain text). glmorph
sends the original and the changed input to a deployed contract and reports where the verdict,
the consensus outcome or the validators' agreement moved.

    relations.py   the relation library; every relation states its invariance and checks it
    receipts.py    studionet transaction -> trimmed record and one observation per judged item
    runner.py      plans original / control / transformed calls, sends them within a budget
    stats.py       flip rates, Wilson intervals, Fisher exact tests
    codelayer.py   runs a contract's own deterministic helpers on original and changed inputs
    ci.py          `python -m glmorph.ci`: the pre-deploy check
    manifest.py    SHA-256 lineage of every data and output file
"""
__version__ = "1.0"
