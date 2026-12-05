"""SPEC 4.1: 20 planted changes reported, 0 false positives, cosmetic edits silent."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from glnetdiff.core import analyze, build_snapshot  # noqa: E402
from glnetdiff.sources import Source  # noqa: E402


def run():
    root = os.path.join(HERE, "fixtures", "planted")
    srcs = {n: Source(n, os.path.join(root, n), "fixture") for n in os.listdir(root)}
    res = analyze(build_snapshot(srcs))
    exp = json.load(open(os.path.join(HERE, "golden", "planted_expected.json")))
    got_c = sorted([c["code"], c["category"], c["subject"]] for c in res["changes"] if c["category"] not in exp["ignored_categories"])
    got_f = sorted([f["code"], f["level"], f["title"]] for f in res["findings"])
    exp_c, exp_f = sorted(exp["changes"]), sorted(exp["findings"])
    hit = [x for x in exp_c if x in got_c] + [x for x in exp_f if x in got_f]
    fp = [x for x in got_c if x not in exp_c] + [x for x in got_f if x not in exp_f]
    miss = [x for x in exp_c if x not in got_c] + [x for x in exp_f if x not in got_f]
    return {"planted": len(exp_c) + len(exp_f), "reported": len(hit), "false_positives": fp, "missed": miss,
            "unchanged_keys_listed": sum(1 for c in res["changes"] if c["category"] == "book.key_unchanged"),
            "pass": len(hit) == 20 and not fp and not miss}


if __name__ == "__main__":
    r = run()
    print(json.dumps(r, indent=1))
    sys.exit(0 if r["pass"] else 1)
