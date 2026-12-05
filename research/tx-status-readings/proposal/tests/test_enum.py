"""Tests for the shared-enum proposal (standard library only). All must pass.

    python3 -I -m unittest discover -s proposal/tests
"""
import copy
import json
import os
import sys
import tempfile
import unittest
import shutil

P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(P)
sys.path.insert(0, P)
sys.path.insert(0, os.path.join(P, "generated"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import extract  # noqa: E402
import gen_constants  # noqa: E402
import genlayer_status as g  # noqa: E402

ARTS = extract.extract(os.path.join(ROOT, "pinned"))


class Enum(unittest.TestCase):
    def test_valid_and_generated_files_current(self):
        ok, why = gen_constants.check(P, ARTS)
        self.assertTrue(ok, why)

    def test_matches_every_protocol_table(self):
        for aid in ("js2.2.0/transactionsStatusNumberToName", "py0.20/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME",
                    "studio/_PROTOCOL_TRANSACTION_STATUS_NAMES"):
            t = next(a for a in ARTS if a["artifact"] == aid)
            for e in t["entries"]:
                self.assertEqual(g.from_code(e["ordinal"])["name"], g.from_name(e["name"])["name"])

    def test_mislabel_regressions(self):
        self.assertEqual(g.from_code(11)["name"], "VALIDATORS_TIMEOUT")   # M2a
        self.assertEqual(g.from_code(12)["name"], "LEADER_TIMEOUT")       # M2b
        self.assertEqual(g.from_code(11)["state"], "decided")             # M2c
        self.assertEqual(g.from_code(13)["state"], "processing")          # M3
        self.assertIsNone(g.finalized_outcome(3))                         # M1
        self.assertEqual(g.decode_legacy("genlayer-js-1.2.0", 11), "READY_TO_FINALIZE")
        self.assertTrue(g.from_code(5)["may_change"])                     # M5: ACCEPTED can still change

    def test_total_and_strict(self):
        for c in range(14):
            self.assertIn(g.from_code(c)["state"], ("processing", "decided", "finalized", "canceled"))
        for bad in (14, 20, -1):
            with self.assertRaises(ValueError):
                g.from_code(bad)
        for bad in ("FAILED", "READY_TO_FINALIZE", ""):
            with self.assertRaises(ValueError):
                g.from_name(bad)
        self.assertEqual(g.from_name("ACTIVATED")["code"], 2)
        self.assertEqual(g.from_name("LeaderTimeout")["code"], g.from_name("LEADER_TIMEOUT")["code"])

    def test_planted_swap_rejected(self):
        """Negative control: swap two entries in a copy of the JSON; the check must fail."""
        d = json.load(open(os.path.join(P, "status_enum.json")))
        bad = copy.deepcopy(d)
        bad["statuses"][5]["name"], bad["statuses"][6]["name"] = bad["statuses"][6]["name"], bad["statuses"][5]["name"]
        bad["statuses"][5]["protocol"], bad["statuses"][6]["protocol"] = bad["statuses"][6]["protocol"], bad["statuses"][5]["protocol"]
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(os.path.join(P, "genlayer_status.schema.json"), tmp)
            json.dump(bad, open(os.path.join(tmp, "status_enum.json"), "w"))
            os.makedirs(os.path.join(tmp, "generated"))
            for fn, text in gen_constants.outputs(bad).items():
                open(os.path.join(tmp, "generated", fn), "w").write(text)
            ok, why = gen_constants.check(tmp, ARTS)
            self.assertFalse(ok)
            self.assertIn("differs from", why)

    def test_schema_violation_rejected(self):
        d = json.load(open(os.path.join(P, "status_enum.json")))
        bad = copy.deepcopy(d)
        bad["statuses"][7]["may_change"] = True
        s = json.load(open(os.path.join(P, "genlayer_status.schema.json")))
        self.assertTrue(gen_constants.validate(bad, s) + gen_constants.invariants(bad))


if __name__ == "__main__":
    unittest.main()
