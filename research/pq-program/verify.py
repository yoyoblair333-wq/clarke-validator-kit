"""Independent check of every number in README.md.

python3 verify.py      -> prints one line per failed check and a final PASS / FAIL line; exit 0 only on PASS

What it checks (standard library only, no network):
 1. Source values. For each claim in data/claims_index.json it re-opens the named source file in the sibling
    study, follows the JSON path (or finds the quoted text), and checks the value equals the indexed value.
 2. Rendering. The value, rendered as the README prints it (e.g. 78628000000823 wei -> "78,628" Gwei), equals the
    claim's `shown` string, and `shown` appears inside the claim's `context`, which appears in README.md.
 3. Coverage. Every number in README.md's prose and tables (outside code, link targets and heading numbers) lies
    inside the context of at least one indexed claim.
 4. Component map. data/component_map.json covers exactly the 24 rows of the CBOM inventory in
    quantum-durable-verdicts with the same exposure and impact, the README table agrees with it row by row, and the
    tallies ("map" claims) are recomputed from it.
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
STUDIES = {
    "quantum-exposure": "research/quantum-exposure",
    "quantum-durable-verdicts": "research/quantum-durable-verdicts",
    "pq-key-registry": "research/pq-key-registry",
    "pq-verify-cost": "research/pq-verify-cost",
    "pq-committee-vrf": "research/pq-committee-vrf",
    "pq-vote-budget": "research/pq-vote-budget",
    "pq-agent-identity": "integrations/pq-agent-identity",
    "ethpq-judge-audit": "research/ethpq-judge-audit",
    "pq-program": "research/pq-program",
}
TOKEN = re.compile(r"(?<![A-Za-z0-9_\-/.,§^])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![A-Za-z0-9_])")


def src_path(study, file):
    return os.path.join(ROOT, STUDIES[study], file)


_cache = {}


def load(study, file):
    key = (study, file)
    if key not in _cache:
        p = src_path(study, file)
        if file.endswith(".json"):
            _cache[key] = json.load(open(p, encoding="utf-8"))
        else:
            _cache[key] = open(p, encoding="utf-8").read()
    return _cache[key]


def follow(doc, path):
    x = doc
    for k in path:
        if isinstance(x, list):
            x = x[int(k)]
        else:
            x = x[k]
    return x


def render(rule, value, path):
    if rule == "int":
        return f"{int(round(value)):,}"
    if rule in ("f1", "f2", "f3"):
        return f"{value:,.{rule[1]}f}"
    if rule == "pct1":
        return f"{value * 100:.1f}"
    if rule == "pctv0":
        return f"{value:.0f}"
    if rule == "pctv1":
        return f"{value:.1f}"
    if rule == "gwei":
        return f"{round(value / 1e9):,}"
    if rule == "gen7":
        return f"{value / 1e18:.7f}"
    if rule == "mb2":
        return f"{value / 1e6:.2f}"
    if rule == "str":
        return str(value)
    if rule == "flag":
        return "flagged" if value is True else "not flagged"
    if rule == "passfail":
        return "passed" if value is True else "failed"
    if rule == "len":
        return str(len(value))
    if rule == "keyint":
        return str(int(path[-1]))
    if rule == "sum":
        return f"{int(round(sum(value))):,}"
    if rule == "sumnum":
        return f"{sum(v for v in value.values() if isinstance(v, (int, float)) and not isinstance(v, bool)):,}"
    if rule == "overpct0":
        a, b = value
        return f"{(a / b - 1) * 100:.0f}"
    raise ValueError(f"unknown render rule {rule}")


def read_value(c):
    doc = load(c["study"], c["file"])
    if c["path"] and isinstance(c["path"][0], list):
        return [follow(doc, p) for p in c["path"]]
    return follow(doc, c["path"])


def map_metrics(cm):
    rows = cm["rows"]
    out = {"rows": len(rows)}
    for r in rows:
        out["status:" + r["status"]] = out.get("status:" + r["status"], 0) + 1
        if r["exposure"] == "forgery" and r["impact"] == "High":
            out["high_forgery"] = out.get("high_forgery", 0) + 1
            k = "high_forgery:" + r["status"]
            out[k] = out.get(k, 0) + 1
    return out


def excluded_spans(md):
    spans = []
    for m in re.finditer(r"```.*?```", md, re.S):
        spans.append(m.span())
    for m in re.finditer(r"`[^`\n]*`", md):
        spans.append(m.span())
    for m in re.finditer(r"\]\([^)]*\)", md):
        spans.append(m.span())
    for m in re.finditer(r"(?m)^#+ \d+\.", md):
        spans.append(m.span())
    return spans


def inside(pos, spans):
    return any(a <= pos < b for a, b in spans)


def main():
    fails = []
    md = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()
    idx = json.load(open(os.path.join(HERE, "data", "claims_index.json"), encoding="utf-8"))
    claims = idx["claims"]
    cm = json.load(open(os.path.join(HERE, "data", "component_map.json"), encoding="utf-8"))
    metrics = map_metrics(cm)
    ids = set()
    counts = {}
    covered = []
    for c in claims:
        cid = c["id"]
        if cid in ids:
            fails.append(f"{cid}: duplicate claim id")
        ids.add(cid)
        counts[c["kind"]] = counts.get(c["kind"], 0) + 1
        ctx = c["context"]
        if ctx not in md:
            fails.append(f"{cid}: context not found in README: {ctx[:70]!r}")
        for m in re.finditer(re.escape(ctx), md):
            covered.append(m.span())
        shown = c["shown"] if isinstance(c["shown"], list) else [c["shown"]]
        for s in shown:
            if s not in ctx:
                fails.append(f"{cid}: shown {s!r} not in its context")
        k = c["kind"]
        try:
            if k == "json":
                v = read_value(c)
                if v != c["value"]:
                    fails.append(f"{cid}: source value {v!r} != indexed {c['value']!r}")
                if c["render"] == "contains":
                    if c["shown"] not in str(v):
                        fails.append(f"{cid}: {c['shown']!r} not contained in source value {v!r}")
                else:
                    r = render(c["render"], v, c["path"])
                    if r != c["shown"]:
                        fails.append(f"{cid}: rendered {r!r} != shown {c['shown']!r}")
            elif k == "text":
                txt = load(c["study"], c["file"])
                if c["value"] not in txt:
                    fails.append(f"{cid}: quoted text not found in {c['study']}/{c['file']}")
                for s in shown:
                    if s not in c["value"]:
                        fails.append(f"{cid}: {s!r} not in the quoted source text")
            elif k == "map":
                v = metrics.get(c["metric"], 0)
                if str(v) != c["shown"] or v != c["value"]:
                    fails.append(f"{cid}: component map gives {v}, README shows {c['shown']}, index {c['value']}")
            elif k == "structural":
                pass
            else:
                fails.append(f"{cid}: unknown kind {k}")
        except (KeyError, IndexError, OSError, ValueError, TypeError) as e:
            fails.append(f"{cid}: cannot read source ({type(e).__name__}: {e})")

    # 3. coverage
    excl = excluded_spans(md)
    uncovered = []
    ntok = 0
    for m in TOKEN.finditer(md):
        if inside(m.start(), excl):
            continue
        ntok += 1
        if not any(a <= m.start() and m.end() <= b for a, b in covered):
            line = md.count("\n", 0, m.start()) + 1
            uncovered.append(f"line {line}: {m.group()!r}")
    for u in uncovered:
        fails.append(f"number not covered by any claim: {u}")

    # 4. component map vs CBOM inventory and README table
    inv = {r["id"]: r for r in csv.DictReader(open(src_path("quantum-durable-verdicts", "data/inventory.csv"), encoding="utf-8"))}
    rows = {r["id"]: r for r in cm["rows"]}
    if set(rows) != set(inv):
        fails.append(f"component map ids differ from inventory: {sorted(set(rows) ^ set(inv))}")
    for i, r in rows.items():
        if i in inv:
            if r["exposure"] != inv[i]["exposure"]:
                fails.append(f"map {i}: exposure {r['exposure']} != inventory {inv[i]['exposure']}")
            if not inv[i]["impact"].startswith(r["impact"]):
                fails.append(f"map {i}: impact {r['impact']} != inventory {inv[i]['impact']}")
    seen = set()
    for line in md.splitlines():
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) == 7 and re.fullmatch(r"[ABC]\d+(, [ABC]\d+)*", cells[0]):
            for i in cells[0].split(", "):
                seen.add(i)
                r = rows.get(i)
                if not r:
                    fails.append(f"README row {i}: not in component map")
                    continue
                if cells[2] != r["exposure"]:
                    fails.append(f"README row {i}: exposure {cells[2]} != {r['exposure']}")
                if cells[3] != r["impact"]:
                    fails.append(f"README row {i}: impact {cells[3]} != {r['impact']}")
                if cells[5].split(" ")[0] != r["status"]:
                    fails.append(f"README row {i}: status {cells[5]} != {r['status']}")
    if seen != set(rows):
        fails.append(f"README component table rows differ from the map: {sorted(seen ^ set(rows))}")

    for f in fails:
        print("FAIL", f)
    n = len(claims)
    summary = (f"{n} claims ({', '.join(f'{v} {k}' for k, v in sorted(counts.items()))}); "
               f"{ntok} numbers in the README, {ntok - len(uncovered)} covered; "
               f"component map {len(rows)} rows, {len(seen)} in the README table")
    if fails:
        print(f"FAIL: {len(fails)} problems. {summary}")
        return 1
    print(f"PASS: {summary}; every source value re-read and matched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
