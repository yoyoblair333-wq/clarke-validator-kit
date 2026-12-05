"""S3: decode each on-chain score() return from the raw receipts (genlayer-py's calldata decoder) and compare every
integer and every per-item SP label with the offline computation in data/results.json -> data/live_compare.json."""
import base64
import json
import os

from genlayer_py.abi import calldata

from . import DATA, seats


def run():
    res = json.load(open(os.path.join(DATA, "results.json")))
    run_ = json.load(open(seats.RUN))
    recs = seats.records()
    want = json.loads(json.dumps(dict(res["S3_offline"], name="seats_v1", text_sha256=res["score_text_sha256"])))
    out = {"checks": []}
    for name, rec in sorted(run_["scores"].items()):
        t = recs.get((rec.get("tx") or "").lower())
        got = None
        if t:
            raw = base64.b64decode(t["consensus_data"]["leader_receipt"][0]["result"])
            if raw[:1] == b"\x00":
                got = json.loads(json.dumps(calldata.decode(raw[1:])))
        fields = 0
        same = 0
        if isinstance(got, dict):
            for part in ("leader", "seats"):
                for k, v in want[part].items():
                    fields += 1
                    same += got.get(part, {}).get(k) == v
            for a, b in zip(got.get("items", []), want["items"]):
                fields += 1
                same += a == b
            fields += 1
            same += len(got.get("items", [])) == len(want["items"])
        out["checks"].append({"step": name, "tx": rec.get("tx"), "result": t and t.get("result_name"),
                              "identical": got == want, "fields_identical": same, "fields_total": fields})
    out["identical"] = sum(c["identical"] for c in out["checks"])
    out["total"] = len(out["checks"])
    out["pass"] = out["total"] == 2 and out["identical"] == 2
    json.dump(out, open(os.path.join(DATA, "live_compare.json"), "w"), indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps({k: v for k, v in run().items() if k != "checks"}))
