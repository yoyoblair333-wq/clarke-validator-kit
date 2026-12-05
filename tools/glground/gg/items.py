"""The item set: the frozen blindspot-set v1 (research/burden-flip, read-only) and the LegalBench items it
points to (research/jury-vs-single/data/items.jsonl, read-only).

    python -m gg.items            verify both SHA-256s and every pointer; write data/items_lock.json and
                                  data/blind_questions.json (id, type, question only: no gold, no W/R role)

The blind file is what the checklists were written from. It is sorted by SHA-256 of the item id, so its
order carries no information about the W / R split.
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
FROZEN = os.path.join(KIT, "research", "burden-flip", "data", "blindspot_v1.json")
FROZEN_SHA = os.path.join(KIT, "research", "burden-flip", "data", "blindspot_v1.sha256")
EXPECTED_SHA = "faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c"
DATA = os.path.join(ROOT, "data")


def sha(b) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def frozen() -> dict:
    raw = open(FROZEN, "rb").read()
    got = sha(raw)
    pinned = open(FROZEN_SHA).read().split()[0]
    if got != pinned or got != EXPECTED_SHA:
        raise SystemExit("blindspot_v1.json SHA-256 mismatch: %s (file) %s (sha file) %s (pinned here)" % (
            got, pinned, EXPECTED_SHA))
    return json.loads(raw)


def _lines(path):
    return open(os.path.join(KIT, path), "rb").read().split(b"\n")


def load_items() -> list:
    """Every W and R item with its LegalBench question and text, pointers verified."""
    d = frozen()
    src = d["source_items"]
    if sha(open(os.path.join(KIT, src["file"]), "rb").read()) != src["sha256"]:
        raise SystemExit("source items file changed")
    lines = _lines(src["file"])
    out = []
    for role in ("W", "R"):
        for x in d[role]:
            p = x["text_pointer"]
            line = lines[p["line"] - 1]                      # 1-based
            assert sha(line) == p["line_sha256"], x["id"]
            it = json.loads(line)
            assert it["id"] == x["id"] and sha(it["question"] + "\n" + it["text"]) == p["question_text_sha256"], x["id"]
            out.append({"id": x["id"], "role": role, "type": x["type"], "gold": x["gold"],
                        "reference_label": x["reference_label"], "question": it["question"], "text": it["text"],
                        "text_sha256": sha(it["text"]), "partners": x.get("partners"), "matched_to": x.get("matched_to"),
                        "match_tier": x.get("match_tier"), "rounds": x.get("rounds")})
    return out


def blind(items) -> list:
    rows = [{"id": i["id"], "type": i["type"], "question": i["question"]} for i in items]
    return sorted(rows, key=lambda r: sha(r["id"]))


def main():
    items = load_items()
    lock = {"frozen_file": os.path.relpath(FROZEN, KIT), "frozen_sha256": EXPECTED_SHA,
            "sha256_file_agrees": True, "n_items": len(items),
            "n_W": sum(1 for i in items if i["role"] == "W"), "n_R": sum(1 for i in items if i["role"] == "R"),
            "texts": {i["id"]: i["text_sha256"] for i in items}}
    json.dump(lock, open(os.path.join(DATA, "items_lock.json"), "w"), indent=1, sort_keys=True)
    b = blind(items)
    json.dump(b, open(os.path.join(DATA, "blind_questions.json"), "w"), indent=1, ensure_ascii=False)
    print("items: %d (W %d, R %d); frozen SHA-256 OK; %d distinct questions" % (
        len(items), lock["n_W"], lock["n_R"], len({r["question"] for r in b})))
    return 0


if __name__ == "__main__":
    sys.exit(main())
