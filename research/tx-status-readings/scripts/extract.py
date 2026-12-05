"""Extract every transaction-status vocabulary from the pinned sources (standard library only).

Frozen extraction rule (PREREG.md section 2): only enum declarations, number-to-name tables,
name-to-code tables, name lists and the explorer's union type / status arrays are read. Nothing
is inferred from how code uses them. Each entry keeps the file, the 1-based line and the commit.

    python3 -I scripts/extract.py [--pinned DIR] [--out data/crosswalk.json] [--md data/crosswalk.md]

verify.py imports this module and re-runs it against the vendored copies in pinned/.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ------------------------------------------------------------------------------------------------
# Targets: (artifact id, source id, file inside the source, parser, anchor regex, scope)
# scope "status" = the subject of this study; "result" = consensus-result tables that the SDKs'
# lifecycle projection reads for finalized transactions (needed to check the projection).
# ------------------------------------------------------------------------------------------------
JS1N = "genlayer-js-1.2.0-npm"
JS1M = "genlayer-js-main-1b7f50a"
JS2 = "genlayer-js-2.2.0"
PY19 = "genlayer-py-0.19.2"
PY20 = "genlayer-py-0.20-dev-38dc2be"
ST = "genlayer-studio-v0.123.6"
GS = "genlayer-testing-suite-aa8f27f"

TARGETS = [
    # genlayer-js 1.2.0 as published on npm (compiled)
    ("js1.2.0/TransactionStatus", JS1N, "dist/chunk-EY35NPSE.js", "js_dist_enum", r"^var TransactionStatus = ", "status"),
    ("js1.2.0/transactionsStatusNumberToName", JS1N, "dist/chunk-EY35NPSE.js", "js_dist_num", r"^var transactionsStatusNumberToName = \{", "status"),
    ("js1.2.0/DECIDED_STATES", JS1N, "dist/chunk-EY35NPSE.js", "js_dist_list", r"^var DECIDED_STATES = \[", "status"),
    ("js1.2.0/transactionResultNumberToName", JS1N, "dist/chunk-EY35NPSE.js", "js_dist_num", r"^var transactionResultNumberToName = \{", "result"),
    # genlayer-js main source (the 1.x line)
    ("js-main/TransactionStatus", JS1M, "src/types/transactions.ts", "ts_enum", r"^export enum TransactionStatus \{", "status"),
    ("js-main/transactionsStatusNumberToName", JS1M, "src/types/transactions.ts", "ts_num", r"^export const transactionsStatusNumberToName = \{", "status"),
    ("js-main/DECIDED_STATES", JS1M, "src/types/transactions.ts", "ts_list", r"^export const DECIDED_STATES = \[", "status"),
    # genlayer-js 2.2.0
    ("js2.2.0/TransactionStatus", JS2, "src/types/transactions.ts", "ts_enum", r"^export enum TransactionStatus \{", "status"),
    ("js2.2.0/TransactionProtocolStatus", JS2, "src/types/transactions.ts", "ts_enum", r"^export enum TransactionProtocolStatus \{", "status"),
    ("js2.2.0/transactionsStatusNumberToName", JS2, "src/types/transactions.ts", "ts_num", r"^export const transactionsStatusNumberToName = \{", "status"),
    ("js2.2.0/transactionProtocolStatusNumberToName", JS2, "src/types/transactions.ts", "ts_num", r"^export const transactionProtocolStatusNumberToName = \{", "status"),
    ("js2.2.0/DECIDED_STATES", JS2, "src/types/transactions.ts", "ts_list", r"^export const DECIDED_STATES = \[", "status"),
    ("js2.2.0/transactionResultNumberToName", JS2, "src/types/transactions.ts", "ts_num", r"^export const transactionResultNumberToName = \{", "result"),
    # genlayer-py 0.19.2 and 0.20-dev
    ("py0.19.2/ProtocolTransactionStatus", PY19, "genlayer_py/types/transactions.py", "py_enum", r"^class ProtocolTransactionStatus\(", "status"),
    ("py0.19.2/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME", PY19, "genlayer_py/types/transactions.py", "py_num", r"^PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME = \{", "status"),
    ("py0.19.2/TRANSACTION_RESULT_NUMBER_TO_NAME", PY19, "genlayer_py/types/transactions.py", "py_num", r"^TRANSACTION_RESULT_NUMBER_TO_NAME = \{", "result"),
    ("py0.20/ProtocolTransactionStatus", PY20, "genlayer_py/types/transactions.py", "py_enum", r"^class ProtocolTransactionStatus\(", "status"),
    ("py0.20/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME", PY20, "genlayer_py/types/transactions.py", "py_num", r"^PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME = \{", "status"),
    ("py0.20/TRANSACTION_RESULT_NUMBER_TO_NAME", PY20, "genlayer_py/types/transactions.py", "py_num", r"^TRANSACTION_RESULT_NUMBER_TO_NAME = \{", "result"),
    # Studio backend
    ("studio/TransactionStatus(db)", ST, "backend/database_handler/models.py", "py_enum", r"^class TransactionStatus\(enum\.Enum\)", "status"),
    ("studio/TRANSACTION_STATUS_CODES", ST, "backend/database_handler/transactions_processor.py", "py_code", r"^TRANSACTION_STATUS_CODES = \{", "status"),
    ("studio/_PROTOCOL_TRANSACTION_STATUS_NAMES", ST, "backend/protocol_rpc/endpoints.py", "py_tuple", r"^_PROTOCOL_TRANSACTION_STATUS_NAMES = \(", "status"),
    ("studio/_DECISION_STATUSES", ST, "backend/protocol_rpc/endpoints.py", "py_set_members", r"^_DECISION_STATUSES = \{", "status"),
    ("studio/consensus_result_type_code", ST, "backend/consensus/types.py", "py_member_code", r"^def consensus_result_type_code\(", "result"),
    # Studio explorer
    ("explorer/TransactionStatus", ST, "explorer/src/lib/types.ts", "ts_union", r"^export type TransactionStatus =", "status"),
    ("explorer/TERMINAL_STATUSES", ST, "explorer/src/lib/constants.ts", "ts_list", r"^export const TERMINAL_STATUSES", "status"),
    ("explorer/TRANSACTION_TABS.in_progress", ST, "explorer/src/lib/constants.ts", "ts_tab", r'id: "in_progress"', "status"),
    ("explorer/TRANSACTION_TABS.completed", ST, "explorer/src/lib/constants.ts", "ts_tab", r'id: "completed"', "status"),
    ("explorer/TRANSACTION_TABS.failed", ST, "explorer/src/lib/constants.ts", "ts_tab", r'id: "failed"', "status"),
    # GLSim
    ("glsim/TxStatus", GS, "glsim/state.py", "py_enum", r"^class TxStatus\(", "status"),
]


def canon(name):
    """Vocabulary-neutral key: 'LeaderTimeout', 'LEADER_TIMEOUT', 'Leader Timeout' -> 'LEADERTIMEOUT'."""
    return re.sub(r"[^A-Z0-9]", "", str(name).upper())


def _block(lines, start, closer):
    """Lines from start (inclusive) up to the first line matching closer, as (lineno, text)."""
    out = []
    for i in range(start, len(lines)):
        out.append((i + 1, lines[i]))
        if i > start and re.match(closer, lines[i]):
            break
    return out


def _py_class_block(lines, start):
    out = [(start + 1, lines[start])]
    for i in range(start + 1, len(lines)):
        t = lines[i]
        if t.strip() and not t.startswith((" ", "\t")):
            break
        out.append((i + 1, t))
    return out


def _enum_map(lines, kind):
    """member -> value for every enum in a file (used to resolve 'Enum.MEMBER' references)."""
    m = {}
    if kind == "ts":
        cur = None
        for t in lines:
            h = re.match(r"^export enum (\w+) \{", t)
            if h:
                cur = h.group(1)
                continue
            if cur:
                if t.startswith("}"):
                    cur = None
                    continue
                e = re.match(r'^\s*(\w+)\s*=\s*"([^"]*)"', t)
                if e:
                    m[f"{cur}.{e.group(1)}"] = e.group(2)
    else:
        cur = None
        for t in lines:
            h = re.match(r"^class (\w+)\(", t)
            if h:
                cur = h.group(1)
                continue
            if cur and t.strip() and not t.startswith((" ", "\t")):
                cur = None
            if cur:
                e = re.match(r'^\s+(\w+)\s*=\s*"([^"]*)"', t)
                if e:
                    m[f"{cur}.{e.group(1)}"] = e.group(2)
    return m


def parse(kind, lines, start):
    """Return a list of entries {ordinal, member, name, line}; ordinal is None for name-only lists."""
    E = []
    if kind == "js_dist_enum":
        for ln, t in _block(lines, start, r"^\}\)"):
            e = re.match(r'^\s*\w+\["(\w+)"\] = "([^"]*)";', t)
            if e:
                E.append({"ordinal": None, "member": e.group(1), "name": e.group(2), "line": ln})
    elif kind == "js_dist_num":
        for ln, t in _block(lines, start, r"^\};"):
            e = re.match(r'^\s*"(\d+)": "([^"]*)"', t)
            if e:
                E.append({"ordinal": int(e.group(1)), "member": None, "name": e.group(2), "line": ln})
    elif kind == "js_dist_list":
        for ln, t in _block(lines, start, r"^\];"):
            e = re.match(r'^\s*"([^"]*)"', t)
            if e:
                E.append({"ordinal": None, "member": None, "name": e.group(1), "line": ln})
    elif kind == "ts_enum":
        for ln, t in _block(lines, start, r"^\}"):
            e = re.match(r'^\s*(\w+)\s*=\s*"([^"]*)"', t)
            if e:
                E.append({"ordinal": None, "member": e.group(1), "name": e.group(2), "line": ln})
    elif kind == "ts_num":
        em = _enum_map(lines, "ts")
        for ln, t in _block(lines, start, r"^\};"):
            e = re.match(r'^\s*"(\d+)":\s*(\w+\.\w+)', t)
            if e:
                E.append({"ordinal": int(e.group(1)), "member": e.group(2), "name": em.get(e.group(2)), "line": ln})
    elif kind == "ts_list":
        em = _enum_map(lines, "ts")
        for ln, t in _block(lines, start, r"^\s*\];?\s*$"):
            body = t.split("=", 1)[1] if ln == start + 1 and "=" in t else t
            for ref in re.findall(r"\b([A-Z]\w*\.[A-Z_]+)\b", body):
                E.append({"ordinal": None, "member": ref, "name": em.get(ref), "line": ln})
            for lit in re.findall(r'"([A-Z_]+)"', body):
                E.append({"ordinal": None, "member": None, "name": lit, "line": ln})
    elif kind == "ts_union":
        for ln, t in _block(lines, start, r".*;\s*$"):
            for lit in re.findall(r"'([A-Z_]+)'", t):
                E.append({"ordinal": None, "member": None, "name": lit, "line": ln})
    elif kind == "ts_tab":
        for ln, t in _block(lines, start, r".*statuses:"):
            if "statuses:" in t:
                for lit in re.findall(r'"([A-Z_]+)"', t.split("statuses:", 1)[1]):
                    E.append({"ordinal": None, "member": None, "name": lit, "line": ln})
    elif kind == "py_enum":
        for ln, t in _py_class_block(lines, start):
            e = re.match(r'^\s+(\w+)\s*=\s*"([^"]*)"', t)
            if e:
                E.append({"ordinal": None, "member": e.group(1), "name": e.group(2), "line": ln})
    elif kind == "py_num":
        em = _enum_map(lines, "py")
        for ln, t in _block(lines, start, r"^\}"):
            e = re.match(r'^\s*"(\d+)":\s*(\w+\.\w+)', t)
            if e:
                E.append({"ordinal": int(e.group(1)), "member": e.group(2), "name": em.get(e.group(2)), "line": ln})
    elif kind == "py_code":
        for ln, t in _block(lines, start, r"^\}"):
            e = re.match(r'^\s*"(\w+)":\s*(\d+)', t)
            if e:
                E.append({"ordinal": int(e.group(2)), "member": None, "name": e.group(1), "line": ln})
    elif kind == "py_tuple":
        k = 0
        for ln, t in _block(lines, start, r"^\)"):
            e = re.match(r'^\s*"(\w+)",', t)
            if e:
                E.append({"ordinal": k, "member": None, "name": e.group(1), "line": ln})
                k += 1
    elif kind == "py_set_members":
        em = _enum_map(lines, "py")
        for ln, t in _block(lines, start, r"^\}"):
            e = re.match(r"^\s*(\w+)\.(\w+)\.value,", t)
            if e:
                E.append({"ordinal": None, "member": f"{e.group(1)}.{e.group(2)}", "name": e.group(2), "line": ln})
    elif kind == "py_member_code":
        for ln, t in _block(lines, start, r"^\s*\}\[result\]"):
            e = re.match(r"^\s*ConsensusResult\.(\w+):\s*(\d+),", t)
            if e:
                E.append({"ordinal": int(e.group(2)), "member": "ConsensusResult." + e.group(1), "name": e.group(1), "line": ln})
    else:
        raise ValueError(kind)
    return E


def extract(pinned=None):
    pinned = pinned or os.path.join(HERE, "pinned")
    srcs = json.load(open(os.path.join(HERE, "SOURCES.json")))["sources"]
    out = []
    for aid, sid, rel, kind, anchor, scope in TARGETS:
        path = os.path.join(pinned, os.path.basename(srcs[sid]["pinned_dir"]), rel)
        lines = open(path, encoding="utf-8").read().split("\n")
        hits = [i for i, t in enumerate(lines) if re.search(anchor, t)]
        if len(hits) != 1:
            raise SystemExit(f"{aid}: anchor {anchor!r} matched {len(hits)} lines in {rel}")
        entries = parse(kind, lines, hits[0])
        if not entries:
            raise SystemExit(f"{aid}: no entries parsed")
        for e in entries:
            e["canon"] = canon(e["name"])
        out.append({
            "artifact": aid, "source": sid, "client": srcs[sid]["client"], "file": rel,
            "commit": srcs[sid].get("commit") or srcs[sid].get("package"), "scope": scope, "kind": kind,
            "anchor_line": hits[0] + 1, "lines": [entries[0]["line"], entries[-1]["line"]], "entries": entries,
        })
    return out


def _short(c):
    c = str(c)
    return c[:7] if re.fullmatch(r"[0-9a-f]{40}", c) else c


def to_markdown(arts):
    """One-page table: one row per canonical status, one column per status artifact."""
    cols = [a for a in arts if a["scope"] == "status"]
    order = ["UNINITIALIZED", "PENDING", "ACTIVATED", "PROPOSING", "COMMITTING", "REVEALING", "ACCEPTED",
             "UNDETERMINED", "FINALIZED", "CANCELED", "APPEALREVEALING", "APPEALCOMMITTING",
             "READYTOFINALIZE", "VALIDATORSTIMEOUT", "LEADERTIMEOUT", "LEADERREVEALING", "FAILED"]
    seen = {e["canon"] for a in cols for e in a["entries"]}
    rows = [c for c in order if c in seen] + sorted(seen - set(order))
    head = "| status | " + " | ".join(f"`{a['artifact']}`" for a in cols) + " |"
    sep = "|:--|" + "|".join(":-:" for _ in cols) + "|"
    out = ["# Status crosswalk (generated by scripts/extract.py; do not edit)", "",
           "Cell = ordinal if the artifact assigns one, otherwise a check mark if the name is a member; blank = absent.",
           "Line numbers and commits are in crosswalk.json.", "", head, sep]
    for c in rows:
        cells = []
        for a in cols:
            hit = [e for e in a["entries"] if e["canon"] == c]
            if not hit:
                cells.append("")
            elif hit[0]["ordinal"] is not None:
                cells.append(",".join(str(e["ordinal"]) for e in hit))
            else:
                cells.append("✓")
        out.append(f"| {c} | " + " | ".join(cells) + " |")
    out.append("")
    out.append("Files: " + "; ".join(sorted({f"`{a['artifact']}` = {a['file']}:{a['lines'][0]}–{a['lines'][1]} @ {_short(a['commit'])}" for a in cols})))
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    pinned = args[args.index("--pinned") + 1] if "--pinned" in args else None
    outp = os.path.join(HERE, args[args.index("--out") + 1] if "--out" in args else "data/crosswalk.json")
    mdp = os.path.join(HERE, args[args.index("--md") + 1] if "--md" in args else "data/crosswalk.md")
    arts = extract(pinned)
    with open(outp, "w") as f:
        json.dump({"rule": "PREREG.md section 2", "artifacts": arts}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(mdp, "w") as f:
        f.write(to_markdown(arts))
    print(f"{len(arts)} artifacts, {sum(len(a['entries']) for a in arts)} entries -> {os.path.relpath(outp, HERE)}")


if __name__ == "__main__":
    main()
