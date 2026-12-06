"""Copy the differential runs into data/records/, replacing withheld records by commitments.

    WITHHOLD=<list of paths> python scripts/publish_records.py RUNS_DIR

A withheld record (a path that touches a class reported privately, amendment A6) is written as
    {"variant", "mapping", "bucket", "protocol_valid", "withheld": sha256(original line)}
so the public files still count it and a later disclosure can be checked against the hash.
Also writes data/nc1_second_run_line_hashes.json (NC1) from the second main run.
"""
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import compare as C  # noqa: E402

RUNS = [("main", "registered"), ("main", "A2"), ("funders", "registered"), ("funders", "A2"),
        ("replay", "registered"), ("replay", "A2"), ("br1", "registered"), ("br1fix", "registered")]


def write_gz(path, lines):
    with open(path, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as fh:
            for line in lines:
                fh.write((line + "\n").encode())


def main():
    runs_dir = sys.argv[1]
    withhold = {json.dumps(p) for p in json.load(open(os.environ["WITHHOLD"]))}
    os.makedirs(os.path.join(ROOT, "data", "records"), exist_ok=True)
    counts = {}
    for variant, mapping in RUNS:
        src = os.path.join(runs_dir, f"{variant}_{mapping}.jsonl.gz")
        out = []
        n_w = 0
        for line in gzip.open(src, "rt"):
            line = line.rstrip("\n")
            rec = json.loads(line)
            if json.dumps(rec["path"]) in withhold:
                n_w += 1
                out.append(json.dumps({"variant": rec["variant"], "mapping": rec["mapping"],
                                       "bucket": C.bucket(rec["path"]), "protocol_valid": C.protocol_valid(rec["path"]),
                                       "withheld": hashlib.sha256(line.encode()).hexdigest()},
                                      sort_keys=True, separators=(",", ":")))
            else:
                out.append(line)
        write_gz(os.path.join(ROOT, "data", "records", f"{variant}_{mapping}.jsonl.gz"), out)
        counts[f"{variant}_{mapping}"] = {"records": len(out), "withheld": n_w}
    second = [hashlib.sha256(line.rstrip("\n").encode()).hexdigest()
              for line in gzip.open(os.path.join(runs_dir, "main_registered_b.jsonl.gz"), "rt")]
    json.dump({"what": "sha256 of every record line of a second, separate-process run of the main set (registered mapping)",
               "line_sha256": second}, open(os.path.join(ROOT, "data", "nc1_second_run_line_hashes.json"), "w"), indent=0)
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
