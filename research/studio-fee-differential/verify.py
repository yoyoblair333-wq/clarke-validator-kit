"""Re-check this folder from its own files: standard library only, no Studio or simulator checkout.

    python3 -I verify.py

Recomputes every table and verdict in results/ from data/records (scripts/summarize.py) and checks
that the committed results, the README's key numbers, the repro cases, the frozen path set, the
manifest, the withheld-record commitments and the wording/key hygiene all hold. Exit status 1 if
any check fails.
"""
import glob
import gzip
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import summarize  # noqa: E402

P = lambda *a: os.path.join(ROOT, *a)  # noqa: E731
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(("PASS" if ok else "FAIL", name, detail))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def files():
    for path in sorted(glob.glob(os.path.join(ROOT, "**", "*"), recursive=True)):
        if os.path.isfile(path) and "__pycache__" not in path and not path.endswith(".pyc"):
            yield path


def norm(x):
    return json.loads(json.dumps(x, sort_keys=True, default=list))


def main():
    # 1. pre-registration and frozen inputs
    want = open(P("PREREG.sha256")).read().split()[0]
    check("PREREG.md sha256 equals PREREG.sha256", sha(P("PREREG.md")) == want, want[:16])
    prereg = open(P("PREREG.md")).read()
    frozen = re.search(r"`data/paths_2_8.json`.*?`([0-9a-f]{64})` \| `([0-9a-f]{64})`", prereg)
    paths = json.load(open(P("data", "paths_2_8.json")))
    compact = hashlib.sha256(json.dumps(paths["paths"], separators=(",", ":")).encode()).hexdigest()
    check("path set: 1,472 paths, file and list hashes equal the frozen values",
          frozen is not None and len(paths["paths"]) == 1472 and compact == frozen.group(1) and sha(P("data", "paths_2_8.json")) == frozen.group(2))
    # 2. manifest
    bad = []
    for line in open(P("MANIFEST.sha256")):
        h, name = line.split(None, 1)
        name = name.strip()
        if not os.path.exists(P(name)) or sha(P(name)) != h:
            bad.append(name)
    listed = {line.split(None, 1)[1].strip() for line in open(P("MANIFEST.sha256"))}
    unlisted = [os.path.relpath(p, ROOT) for p in files() if os.path.relpath(p, ROOT) not in listed | {"MANIFEST.sha256"}]
    check("MANIFEST.sha256 matches every file and lists every file", not bad and not unlisted, ", ".join((bad + unlisted)[:5]))
    # 3. every table and verdict recomputed
    s = summarize.build()
    check("results/summary.json equals a fresh recomputation from data/records",
          norm(s) == norm(json.load(open(P("results", "summary.json")))))
    check("results/tables.md equals a fresh rendering", summarize.tables_md(s) == open(P("results", "tables.md")).read())
    check("calibration gate PASS (4 Studio tests, 4 adapter vectors incl. 27 quotes)",
          s["calibration gate"] == {"gate": "PASS", "studio tests pass": 4, "adapter vectors pass": 4})
    check("H1 not supported (registered 20/29, amended 25/29)",
          s["H1"]["registered"]["agree"] == 20 and s["H1"]["amended (A2+A3)"]["agree"] == 25
          and s["H1"]["registered"]["verdict"] == s["H1"]["amended (A2+A3)"]["verdict"] == "not supported")
    check("H2 supported under both rules", s["H2"]["registered"]["verdict"] == s["H2"]["amended (A2+A3)"]["verdict"] == "supported")
    check("NC1, NC2, NC3 pass", s["NC1 determinism"]["pass"] and s["NC2 wrong bond surfaces"]["pass"] and s["NC3 no-appeal paths"]["pass"])
    cons = s["conservation (public records, main registered)"]
    check("conservation identities hold on every public record",
          cons["records"] == cons["Studio identity holds"] == cons["simulator identity holds"])
    # 4. README numbers
    readme = open(P("README.md")).read()
    reg = s["main, registered mapping and rule"]["buckets"]["all paths"]
    amd = s["main, amendments A2+A3"]["buckets"]["all paths"]
    amv = s["main, amendments A2+A3"]["buckets"]["protocol-valid paths"]
    cls = s["main, amendments A2+A3"]["classes"]

    def tot(rows, k):
        return sum(rows[b][k] for b in summarize.BUCKETS)
    wanted = {
        "registered agree": f"{tot(reg, 'agree'):,}", "registered diverge": f"{tot(reg, 'diverge'):,}",
        "amended agree": f"{tot(amd, 'agree'):,}", "amended diverge": f"{tot(amd, 'diverge'):,}",
        "withheld": f"{s['paths']['withheld (private report)']:,}",
        "valid agree": f"{tot(amv, 'agree'):,}", "valid diverge": f"{tot(amv, 'diverge'):,}",
        "valid withheld": f"{tot(amv, 'withheld (private report)'):,}",
    }
    for c in ("C1", "C2", "C5", "C6", "C7"):
        wanted[c] = f"| {c} |"
        wanted[c + " count"] = f"{cls[c]['paths (protocol-valid)']}"
    missing = [k for k, v in wanted.items() if v not in readme]
    check("README states the recomputed key numbers", not missing, ", ".join(missing))
    # 5. withheld commitments
    stubs = 0
    for f in glob.glob(P("data", "records", "*.jsonl.gz")):
        for line in gzip.open(f, "rt"):
            rec = json.loads(line)
            if "withheld" in rec:
                stubs += 1
                if not re.fullmatch(r"[0-9a-f]{64}", rec["withheld"]):
                    stubs = -10**9
    check("withheld records are sha256 commitments only", stubs == 579 * 2 + 577 * 2 + 2 * 2, str(stubs))
    # 6. repro cases agree with the records
    recs = {json.dumps(json.loads(line)["path"]): json.loads(line)
            for line in gzip.open(P("data", "records", "main_A2.jsonl.gz"), "rt") if "withheld" not in line}
    N = {"U": "LEADER_RECEIPT_UNDETERMINED", "A": "LEADER_RECEIPT_MAJORITY_AGREE", "D": "LEADER_RECEIPT_MAJORITY_DISAGREE",
         "T": "LEADER_RECEIPT_MAJORITY_TIMEOUT", "L": "LEADER_TIMEOUT", "VA+": "VALIDATOR_APPEAL_SUCCESSFUL",
         "VA-": "VALIDATOR_APPEAL_UNSUCCESSFUL", "LA+": "LEADER_APPEAL_SUCCESSFUL", "LA-": "LEADER_APPEAL_UNSUCCESSFUL",
         "LT+": "LEADER_APPEAL_TIMEOUT_SUCCESSFUL", "LT-": "LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL"}
    cases = json.load(open(P("repro", "cases.json")))
    test_src = open(P("repro", "test_studio_fee_differential.py")).read()
    ok_cases = []
    for c in cases:
        r = recs.get(json.dumps(["START"] + [N[x] for x in c["path"].split()] + ["END"]))
        if r is None:
            continue
        vals = set()
        for row in r["studio"]["settlement_rounds"]:
            vals.add(int(row["timeUnitAmount"]))
        for b in r["studio"]["bond_settlements"]:
            vals |= {int(b["amount"]), int(b["payout"]),
                     sum(int(b.get(k) or 0) for k in ("bondDistributed", "leaderPayout", "senderRefund"))}
        simvals = set(int(x) for x in r["sim"]["paid"]) | set(int(x) for x in r["sim"]["appellant_cost"])
        simvals |= set(int(x) for x in r["sim"]["appellant_earned"]) | {0}
        expected = c["studio"] if c["mode"] == "studio" else c["simulator"]
        if c["studio"] in vals and c["simulator"] in simvals and f"def {c['test']}()" in test_src \
                and f"== {expected}\n" in test_src.split(f"def {c['test']}()")[1].split("\ndef ")[0]:
            ok_cases.append(c["test"])
    check("each repro case's Studio and simulator figures are in its path record, and the test asserts the right one",
          len(ok_cases) == len(cases) == 7, f"{len(ok_cases)}/{len(cases)}")
    # 7. hygiene
    hashes = set(json.load(open(P("prereg", "wording_hashes.json")))["sha256"]) | set(json.load(open(P("prereg", "wording_hashes_extra.json")))["sha256"])
    hits = []
    for path in files():
        if "wording_hashes" in path or path.endswith(".gz"):
            continue
        words = re.findall(r"[a-z0-9\-]+", open(path, encoding="utf-8", errors="ignore").read().lower())
        for n in (1, 2, 3):
            if any(hashlib.sha256(" ".join(words[i:i + n]).encode()).hexdigest() in hashes for i in range(len(words) - n + 1)):
                hits.append(os.path.relpath(path, ROOT))
                break
    check("no listed wording in any file (lists stored as sha256)", not hits, ", ".join(hits[:5]))
    keys = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if os.path.exists(keys):
        def strings(x):
            if isinstance(x, dict):
                for v in x.values():
                    yield from strings(v)
            elif isinstance(x, list):
                for v in x:
                    yield from strings(v)
            elif isinstance(x, str) and len(x) >= 16:
                yield x
        secrets = list(strings(json.load(open(keys))))
        secrets += [v[2:] for v in secrets if v.startswith("0x")]
        leaks = []
        for p in files():
            data = gzip.open(p).read() if p.endswith(".gz") else open(p, "rb").read()
            text = data.decode("utf-8", "ignore")
            if any(x in text for x in secrets):
                leaks.append(os.path.relpath(p, ROOT))
        check("no key string from the local key file in any file", not leaks, ", ".join(leaks[:3]))
    else:
        RESULTS.append(("SKIP", "key scan", "no local key file"))

    for status, name, detail in RESULTS:
        print(f"{status}  {name}" + (f"  ({detail})" if detail else ""))
    n_fail = sum(r[0] == "FAIL" for r in RESULTS)
    print(f"\n{sum(r[0] == 'PASS' for r in RESULTS)} passed, {n_fail} failed, {sum(r[0] == 'SKIP' for r in RESULTS)} skipped")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
