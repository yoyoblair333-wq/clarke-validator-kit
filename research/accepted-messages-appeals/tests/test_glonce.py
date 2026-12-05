"""Offline tests for glonce (stdlib unittest; run: python3 -m unittest discover -s tests).

They cover the library alone, a replay of the Sink contract's three receivers over planted
delivery sequences (duplicates, flips, late and out-of-order deliveries), and the check that
contracts/sink.py embeds glonce/glonce.py verbatim.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "glonce"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from glonce import CONFLICT, DUPLICATE, NEW, STALE, Glonce  # noqa: E402
from receivers import replay  # noqa: E402

P = "0xAbC0000000000000000000000000000000000001"


class TestLibrary(unittest.TestCase):
    def setUp(self):
        self.s = {}
        self.g = Glonce(self.s)

    def test_first_is_new_repeat_is_duplicate(self):
        self.assertEqual(self.g.accepted(P, 1, 0, "ping:odd"), NEW)
        for _ in range(5):
            self.assertEqual(self.g.accepted(P, 1, 0, "ping:odd"), DUPLICATE)

    def test_parent_address_case_does_not_matter(self):
        self.assertEqual(self.g.accepted(P, 1, 0, "x"), NEW)
        self.assertEqual(self.g.accepted(P.lower(), 1, 0, "x"), DUPLICATE)

    def test_slots_are_independent(self):
        self.assertEqual(self.g.accepted(P, 1, 0, "x"), NEW)
        self.assertEqual(self.g.accepted(P, 1, 1, "x"), NEW)
        self.assertEqual(self.g.accepted(P, 2, 0, "x"), NEW)
        self.assertEqual(self.g.accepted("0x" + "22" * 20, 1, 0, "x"), NEW)

    def test_different_payload_same_slot_is_conflict(self):
        self.assertEqual(self.g.accepted(P, 1, 0, "ping:odd"), NEW)
        self.assertEqual(self.g.accepted(P, 1, 0, "ping:even"), CONFLICT)
        self.assertEqual(self.g.accepted(P, 1, 0, "ping:even"), DUPLICATE)

    def test_commit_confirms(self):
        self.g.accepted(P, 1, 0, "ping:odd")
        self.g.accepted(P, 1, 1, "approve")
        r = self.g.finalized(P, 1, [[0, "ping:odd"], [1, "approve"]])
        self.assertEqual(r["status"], "committed")
        self.assertEqual(r["confirmed"], [[0, "ping:odd"], [1, "approve"]])
        self.assertEqual((r["orphaned"], r["missing"], r["quarantined"]), ([], [], 0))

    def test_flip_orphans_and_replaces(self):
        self.g.accepted(P, 1, 0, "ping:odd")
        self.g.accepted(P, 1, 1, "approve")
        self.g.accepted(P, 1, 0, "ping:even")          # re-execution after a successful appeal
        r = self.g.finalized(P, 1, [[0, "ping:even"]])
        self.assertEqual(r["orphaned"], [[0, "ping:odd"], [1, "approve"]])
        self.assertEqual(r["missing"], [[0, "ping:even"]])   # seen, never applied: apply now
        self.assertEqual(r["quarantined"], 2)

    def test_commit_before_any_delivery_applies_missing(self):
        r = self.g.finalized(P, 1, [[0, "ping:odd"], [1, "approve"]])
        self.assertEqual(r["missing"], [[0, "ping:odd"], [1, "approve"]])
        self.assertEqual(self.g.accepted(P, 1, 0, "ping:odd"), STALE)

    def test_duplicate_commit_is_ignored(self):
        self.g.finalized(P, 1, [[0, "a"]])
        r = self.g.finalized(P, 1, [[0, "a"]])
        self.assertEqual(r["status"], "duplicate-commit")
        self.assertEqual((r["missing"], r["orphaned"]), ([], []))

    def test_late_delivery_after_commit_is_stale(self):
        self.g.accepted(P, 1, 0, "a")
        self.g.finalized(P, 1, [[0, "a"]])
        self.assertEqual(self.g.accepted(P, 1, 0, "a"), STALE)
        self.assertEqual(self.g.accepted(P, 1, 0, "b"), STALE)

    def test_store_values_are_strings(self):
        self.g.accepted(P, 1, 0, "a")
        self.g.finalized(P, 1, [[0, "a"]])
        self.assertTrue(all(isinstance(k, str) and isinstance(v, str) for k, v in self.s.items()))


def seq_events(*events):
    return [dict(zip(("kind", "parent", "seq", "idx", "payload"), e)) for e in events]


class TestReceivers(unittest.TestCase):
    """The three receivers of contracts/sink.py, replayed in Python (scripts/receivers.py)."""

    def test_no_appeal(self):
        r = replay(seq_events(("A", P, 1, 0, "ping:odd"), ("A", P, 1, 1, "approve"),
                              ("F", P, 1, None, json.dumps([[0, "ping:odd"], [1, "approve"]]))))
        self.assertEqual((r["naive_credits"], r["g_credits"]), (1, 1))

    def test_kept_appeals_duplicate(self):
        ev = []
        for _ in range(3):           # original + 2 failed appeals, each re-emits the same messages
            ev += [("A", P, 1, 0, "ping:odd"), ("A", P, 1, 1, "approve")]
        ev.append(("F", P, 1, None, json.dumps([[0, "ping:odd"], [1, "approve"]])))
        r = replay(seq_events(*ev))
        self.assertEqual(r["naive_credits"], 3)
        self.assertEqual(r["g_credits"], 1)
        self.assertEqual(r["stats"]["acc_duplicate"], 4)

    def test_flip_orphan(self):
        r = replay(seq_events(("A", P, 1, 0, "ping:odd"), ("A", P, 1, 1, "approve"),
                              ("A", P, 1, 0, "ping:even"),
                              ("F", P, 1, None, json.dumps([[0, "ping:even"]]))))
        self.assertEqual(r["naive_credits"], 1)       # the overturned approval stays credited
        self.assertEqual(r["g_credits"], 0)           # glonce compensates it
        self.assertEqual(r["keyed"][P.lower() + "|1|0"], "ping:odd")   # first-wins keeps the wrong one
        self.assertEqual(r["g_final"][P.lower() + "|1"], [[0, "ping:even"]])

    def test_out_of_order_commit_first(self):
        r = replay(seq_events(("F", P, 1, None, json.dumps([[0, "ping:odd"], [1, "approve"]])),
                              ("A", P, 1, 0, "ping:odd"), ("A", P, 1, 1, "approve")))
        self.assertEqual((r["naive_credits"], r["g_credits"]), (1, 1))
        self.assertEqual(r["stats"]["acc_stale"], 2)

    def test_many_parents(self):
        ev = []
        for s in range(1, 21):
            odd = s % 2
            p0 = "ping:" + ("odd" if odd else "even")
            ev += [("A", P, s, 0, p0)] * 2
            if odd:
                ev += [("A", P, s, 1, "approve")] * 2
            items = [[0, p0]] + ([[1, "approve"]] if odd else [])
            ev.append(("F", P, s, None, json.dumps(items)))
        r = replay(seq_events(*ev))
        self.assertEqual(r["naive_credits"], 20)
        self.assertEqual(r["g_credits"], 10)


class TestEmbedding(unittest.TestCase):
    def test_sink_embeds_glonce_verbatim(self):
        with open(os.path.join(ROOT, "glonce", "glonce.py")) as f:
            lib = f.read()
        with open(os.path.join(ROOT, "contracts", "sink.py")) as f:
            sink = f.read()
        a = lib[lib.index("# GLONCE-BEGIN"):lib.index("# GLONCE-END")]
        b = sink[sink.index("# GLONCE-BEGIN"):sink.index("# GLONCE-END")]
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
