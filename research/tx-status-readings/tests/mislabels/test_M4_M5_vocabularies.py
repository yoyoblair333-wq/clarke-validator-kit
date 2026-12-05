"""M4 (GLSim) and M5 (explorer): vocabulary conformance tests against the pinned sources and the live log.

    python3 -I -m unittest discover -s tests/mislabels -p 'test_*.py'

Both FAIL at the pinned commits; each says what change makes it pass.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import extract  # noqa: E402

ARTS = {a["artifact"]: a for a in extract.extract(os.path.join(ROOT, "pinned"))}
PROTOCOL = {e["canon"] for e in ARTS["studio/_PROTOCOL_TRANSACTION_STATUS_NAMES"]["entries"]}


def live_sequences():
    seq = {}
    for line in open(os.path.join(ROOT, "data/live/events.jsonl")):
        e = json.loads(line)
        if e.get("kind") == "status" and e.get("raw_status"):
            s = seq.setdefault(e["label"], [])
            if not s or s[-1] != e["raw_status"]:
                s.append(e["raw_status"])
    return seq


class Vocabularies(unittest.TestCase):
    def test_M4_glsim_statuses_are_protocol_statuses(self):
        """GLSim's TxStatus must only use names every SDK can read. Fails on FAILED (glsim/state.py:24)."""
        names = {e["canon"] for e in ARTS["glsim/TxStatus"]["entries"]}
        self.assertEqual(names - PROTOCOL, set())

    def test_M5_explorer_terminal_statuses_do_not_change_later(self):
        """The explorer stops polling at TERMINAL_STATUSES (explorer/src/lib/constants.ts:6-13). Every status in
        that set must be one studionet never changes afterwards. Fails: ACCEPTED, UNDETERMINED, LEADER_TIMEOUT
        and VALIDATORS_TIMEOUT all moved to FINALIZED in the live run."""
        terminal = {e["name"] for e in ARTS["explorer/TERMINAL_STATUSES"]["entries"]}
        changed = set()
        for label, sq in live_sequences().items():
            for i, st in enumerate(sq[:-1]):
                if st in terminal:
                    changed.add(st)
        self.assertEqual(changed, set())


if __name__ == "__main__":
    unittest.main()
