#!/usr/bin/env python3
"""Build the claims ledger from the pinned text layer of the five papers.

Standard library only. Implements rules E1-E6 and sections 3-5 of
PREREGISTRATION.md. Usage:

    python3 extract.py [--papers DIR] [--frozen-only]

--frozen-only runs the extraction rules exactly as pre-registered, without the
documented deviations (see README, "Deviations from the pre-registration").
Outputs: ledger.json, ledger.csv, edges.csv, index.html (via build_page.py).
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

PAPERS = {
    "WP": ("genlayer-whitepaper-v2", 15,
           "ab2ec10a890d90daf3995cdbba83c7b33c92aa515c1bf4684fece0ae92d66974",
           "bed9c70ac91e8cf564d80673bb9e8c06e469c2a873289f65f71f507f158358dc"),
    "P1": ("part-1-aggregate-disambiguation-systems", 43,
           "411048271c9c1a31fca4d65fc12efda038d60b5933c7311203e092d3e22cb48d",
           "90d8ed18c580e4cb441d731bcdcbf235479340138f5959ee7aaa6fe84e2067f5"),
    "P2": ("part-2-adaptive-economic-disambiguation", 35,
           "05650b5890d6b0394f99331728b9e28d1dbc9f73c33fe70490c7a08a69198a6b",
           "1d4b99bec5ccd7846d50b64eec2390b4906f231d1f2f55a126a30e01ae07a17a"),
    "P3": ("part-3-layered-formal-verification", 8,
           "231f9096a5daf074542ac6e9a5124789ed60fe485de2c22bc3b49ebd86014c3c",
           "02c822b611df1c408b4703d746fd25472485c4194f7b0ceb76461d45a16eef03"),
    "P4": ("part-4-multi-agent-appeal-games", 21,
           "68f7f4dae2e666da50624006ad4f77c003bae4c18a95c1a5706f7a4ac554f78a",
           "95343f27d2c35c875ef7bca1a2c6d5a89e7352b1c05490b6eb5b38108a0e8def"),
}
UPSTREAM_REPO = "github.com/genlayerlabs/research"
UPSTREAM_COMMIT = "9ffae92cf4d102a8527a074eafbbd830af2ea721"

KINDS = ["Mechanism Invariant", "Theorem", "Lemma", "Proposition", "Corollary",
         "Definition", "Remark", "Example", "Assumption", "Claim", "Conjecture",
         "Finding"]
KIND_TYPE = {k: k.lower().replace(" ", "_") for k in KINDS}
THEOREM_LIKE = {"theorem", "lemma", "proposition", "corollary", "mechanism_invariant"}
COMMENTARY = {"remark", "example"}
LABEL = r"(?:[A-Z]{1,2}\d*|\d+)(?:\.\d+)+"
KIND_RE = "|".join(re.escape(k) for k in KINDS)
STMT_RE = re.compile(r"^(" + KIND_RE + r")\s+(" + LABEL + r")(\s+\(|\.(?=\s|$))")
KIND_ONLY_RE = re.compile(r"^(" + KIND_RE + r")\s*$")
REF_RE = re.compile(r"\b(" + KIND_RE + r")s?\s+(" + LABEL + r")((?:\s*(?:,|and|or)\s*" + LABEL + r")*)")
REF_MORE_RE = re.compile(LABEL)
PART_REF_RE = re.compile(r"Part\s+([1-4])\D{0,20}?\b(" + KIND_RE + r")\s+(" + LABEL + r")")
# Deviation D3: a cross-paper reference must be adjacent ("Part 1's Theorem 2.1").
PART_REF_STRICT_RE = re.compile(r"Part\s+([1-4])(?:['’]s)?\s+(" + KIND_RE + r")\s+(" + LABEL + r")")
HEADING_RE = re.compile(r"^(\d+|[A-Z]|S\d+)(\.\d+)*\s+[A-Z]")
P3_PROP_RE = re.compile(r"^\s+(TypeOK|CR\d|S\d|Tribunal|L\d(?:–L\d)?)\s+(Safety|Liveness|Pending)\s+(.*)$")
ASSUM_RE = re.compile(r"\bassum", re.I)

RESULT_SECTIONS = {
    "WP": [("4 Optimistic Democracy: the implemented protocol", "7 Security: characterized failure modes and countermeasures"),
           ("A Protocol parameters (pinned revision)", "References")],
    "P1": [("3 Synthetic Results", "5 Discussion")],
    "P2": [("3 Results", "5 Discussion"),
           ("E.3 Numerical Examples: Exact, Not Bounds", "F Convergence Under Appeals"),
           ("S1 Numerical Validation Details", "S3 Reproducibility")],
    "P3": [("5 Case Study: Re-verification Against a Moving Protocol", "7 Related Work"),
           ("A Property Catalog", None)],
    "P4": [("3 Results", "5 Discussion"),
           ("S1 Deterministic Numerical Illustrations", "S2 Reproducibility")],
}

NUM_RE = re.compile(r"(10[−\-]\d+|10\^-?\d+|\d+(?:\.\d+)?e[−\-]?\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d+)([%×])?")
DROP_PREFIXES = ["Sections", "Section", "§", "Figure", "Fig.", "Table", "Appendix", "Part",
                 "Theorem", "Lemma", "Proposition", "Corollary", "Definition", "Remark",
                 "Example", "issue #", "#", "["]


def norm_ws(s):
    return re.sub(r"\s+", " ", s).strip()


def load(papers_dir):
    out = {}
    for key, (stem, pages, pdf_sha, txt_sha) in PAPERS.items():
        path = os.path.join(papers_dir, stem + ".txt")
        raw = open(path, "rb").read()
        got = hashlib.sha256(raw).hexdigest()
        if got != txt_sha:
            sys.exit(f"{path}: SHA-256 {got} does not match pinned {txt_sha}")
        text = raw.decode("utf-8")
        lines = text.split("\n")
        page_of = []
        p = 1
        for ln in lines:
            # page of a line = 1 + form feeds before the line start
            page_of.append(p)
            p += ln.count("\f")
        if text.count("\f") != pages:
            sys.exit(f"{key}: {text.count(chr(12))} form feeds, expected {pages}")
        out[key] = {"lines": [ln.replace("\f", "") for ln in lines], "page_of": page_of}
    return out


def find_headings(lines):
    heads = []
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or ". . ." in s or len(s) > 80 or s.endswith((".", ",", ";")):
            continue
        if HEADING_RE.match(s):
            heads.append(i)
    return heads


def last_line_index(lines, text):
    idx = None
    for i, ln in enumerate(lines):
        if norm_ws(ln) == text:
            idx = i
    return idx


def section_of(heads, lines, i):
    best = None
    for h in heads:
        if h <= i:
            best = h
        else:
            break
    return norm_ws(lines[best]) if best is not None else None


def extract_statements(key, lines, deviations):
    found = []
    for i, ln in enumerate(lines):
        s = ln.strip()
        m = STMT_RE.match(s)
        if m:
            found.append((i, m.group(1), m.group(2), s))
            continue
        if KIND_ONLY_RE.match(s):
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            m2 = re.match(r"^(" + LABEL + r")(\s+\(|\.(?=\s|$))", nxt)
            if m2:
                found.append((i, s, m2.group(1), s + " " + nxt))
                continue
            if "kind_only_nearby_label" in deviations:
                # Deviation D1: label printed on a nearby line, mid-line,
                # before its title: "... A.13 (Ladder competitiveness ...".
                for j in (i - 2, i - 1, i + 1, i + 2):
                    if 0 <= j < len(lines):
                        m3 = re.search(r"(?:^|\s)(" + LABEL + r")\s+\(([A-Z][^)]*)", lines[j])
                        if m3 and not re.search(r"(" + KIND_RE + r")\s+$", lines[j][:m3.start(1)]):
                            found.append((j, s, m3.group(1), lines[j].strip()[lines[j].strip().find(m3.group(1)):]))
                            break
    if key == "P3":
        start = last_line_index(lines, "A Property Catalog")
        for i in range(start, len(lines)):
            m = P3_PROP_RE.match(lines[i])
            if m:
                found.append((i, "property", m.group(1), lines[i].strip()))
    return found


def block_end(stmt_lines, heads, i, n):
    cands = [j for j in stmt_lines if j > i] + [h for h in heads if h > i] + [n]
    return min(cands)


DEV = set()


def number_tokens(line):
    """Rule E4 applied to one line; returns list of (start, token)."""
    s = line.strip()
    if re.fullmatch(r"\d+", s):
        return []
    skip_upto = -1
    if "drop_heading_and_label_numbers" in DEV:
        # Deviation D2: the leading section number of a heading line and the
        # label of a labelled statement are not printed results.
        lead = len(line) - len(line.lstrip())
        mh = re.match(r"(\d+(?:\.\d+)+|\d+)\s+[A-Z]", s)
        if mh and (HEADING_RE.match(s) and len(s) <= 80 and ". . ." not in s):
            skip_upto = lead + len(mh.group(1))
        ml = re.match(r"(?:Findings?|Mechanism Invariant|Invariants?)\s+" + r"(\d+(?:\.\d+)+)", s)
        if ml:
            skip_upto = lead + ml.end(1)
    out = []
    for m in NUM_RE.finditer(line):
        if m.start() < skip_upto:
            continue
        tok = m.group(0)
        core = m.group(1)
        a, b = m.start(), m.end()
        before = line[a - 1] if a > 0 else ""
        after = line[b] if b < len(line) else ""
        if before and (before.isascii() and (before.isalpha() or before == "_")):
            continue
        if before == "." and a >= 2 and line[a - 2].isascii() and line[a - 2].isalnum():
            continue
        if after and after.isascii() and (after.isalpha() or after == "_"):
            if not re.match(r"\d+(?:\.\d+)?e", core):
                continue
        if after == "." and b + 1 < len(line) and line[b + 1].isascii() and line[b + 1].isalnum():
            continue
        pre = line[:a].rstrip()
        if any(pre.endswith(p) for p in DROP_PREFIXES):
            continue
        if "drop_heading_and_label_numbers" in DEV:
            if re.search(r"(Findings?|Mechanism Invariants?|Invariants?)$", pre):
                continue
            if re.search(r"\d{4}-\d{2}-$", line[:a]) or re.match(r"-\d{2}-\d{2}", line[b:]):
                continue
        if re.fullmatch(r"\d+", core) and not m.group(2) and before == "(" and after == ")":
            continue
        is_sci = bool(re.match(r"10[−\-^]|\d+(?:\.\d+)?e", core))
        has_dec = "." in core
        has_mark = bool(m.group(2))
        if re.fullmatch(r"\d+", core):
            v = int(core)
            if 1900 <= v <= 2099:
                continue
            if v < 10 and not has_mark and not is_sci:
                continue
        elif not (has_dec or is_sci or has_mark or "," in core):
            continue
        out.append((a, tok))
    return out


def tags_for(text):
    t = text.lower()
    tags = []
    if "i.i.d" in t:
        tags.append("iid")
    if "independen" in t:
        tags.append("independence")
    if "calibrat" in t:
        tags.append("calibration")
    if "risk-neutral" in t or "risk neutral" in t:
        tags.append("risk-neutral")
    if "honest" in t:
        tags.append("honest")
    return tags


def negated(text):
    t = text.lower()
    return bool(re.search(r"\bno\b[^.]{0,60}\bassum|without assum|not assum|\bno\b[^.]{0,40}\bassumption|assumptions? (?:are|is) not|need not assum", t))


def clip_quote(s, start=0, maxlen=200):
    s = s[start:].strip()
    return s[:maxlen].rstrip()


def build(papers_dir, deviations):
    data = load(papers_dir)
    claims = []
    stmt_index = {}   # (paper, kind, label) -> claim id
    duplicates = []
    blocks = {}
    for key, d in data.items():
        lines, page_of = d["lines"], d["page_of"]
        heads = find_headings(lines)
        d["heads"] = heads
        stmts = extract_statements(key, lines, deviations)
        # only first occurrences are statements (E1); later duplicates are
        # references and must not cut the preceding block short
        seen_kl, firsts = set(), []
        for t in stmts:
            if (t[1], t[2]) not in seen_kl:
                seen_kl.add((t[1], t[2]))
                firsts.append(t)
        stmt_line_set = sorted({i for i, *_ in firsts})
        for (i, kind, label, s) in stmts:
            ctype = "property" if kind == "property" else KIND_TYPE[kind]
            kname = "property" if kind == "property" else kind.replace(" ", "")
            cid = f"{key}:{kname}:{label}"
            if (key, kind, label) in stmt_index or cid in {c["id"] for c in claims}:
                duplicates.append({"paper": key, "kind": kind, "label": label, "line": i + 1})
                continue
            end = block_end(stmt_line_set, heads, i, len(lines))
            if ctype == "property":
                end = i + 1
                while end < len(lines) and lines[end].strip() and not P3_PROP_RE.match(lines[end]) and lines[end].startswith(" " * 40):
                    end += 1
            block = lines[i:end]
            btxt = "\n".join(block)
            pi = btxt.find("\nProof.")
            title = None
            mt = re.match(r"^.*?" + re.escape(label) + r"\s+\(([^)]*)\)?", s)
            if mt and ctype != "property":
                title = mt.group(1).strip()
            if ctype == "property":
                pm = P3_PROP_RE.match(lines[i])
                title = pm.group(2)
            raw = lines[i]
            qstart = raw.find(kind) if kind != "property" else raw.find(label)
            if qstart < 0:
                qstart = raw.find(label + " (")
            quote = clip_quote(raw, max(qstart, 0))
            if ctype in THEOREM_LIKE:
                support = "proof_in_paper" if pi >= 0 or block[0].lstrip().startswith("Proof.") else "stated_without_proof"
            else:
                support = "not_applicable"
            nums = []
            for k2, bl in enumerate(block):
                for _, tok in number_tokens(bl):
                    nums.append(tok)
            claim = {
                "id": cid, "paper": key, "type": ctype,
                "kind_label": f"{kind} {label}" if kind != "property" else label,
                "title": title,
                "anchor": {"page": page_of[i], "line": i + 1, "section": section_of(heads, lines, i)},
                "quote": quote, "value": None,
                "depends_on": [], "refers_to": [], "numbers": nums,
                "tags": tags_for(btxt), "paper_support": support,
                "checks": [], "check_status": "unchecked",
            }
            claims.append(claim)
            stmt_index[(key, kind, label)] = cid
            blocks[cid] = (key, i, end, btxt)
        # assumptions
        for i, ln in enumerate(lines):
            if ASSUM_RE.search(ln):
                ctx = " ".join(lines[max(0, i - 1):i + 2])
                tg = tags_for(ctx)
                if negated(ctx):
                    tg.append("negated")
                m = ASSUM_RE.search(ln)
                q = ln.strip()
                if len(q) > 200:
                    off = max(0, ln.find(q) + 0)
                    pos = m.start() - (len(ln) - len(ln.lstrip()))
                    st = max(0, pos - 90)
                    q = q[st:st + 200].strip()
                claims.append({
                    "id": f"{key}:assumption:L{i + 1:04d}", "paper": key, "type": "assumption",
                    "kind_label": None, "title": None,
                    "anchor": {"page": page_of[i], "line": i + 1, "section": section_of(heads, lines, i)},
                    "quote": q, "value": None, "depends_on": [], "refers_to": [], "numbers": [],
                    "tags": tg, "paper_support": "not_applicable", "checks": [], "check_status": "unchecked",
                })
        # numbers in results sections
        for (frm, to) in RESULT_SECTIONS[key]:
            a = last_line_index(lines, frm)
            b = last_line_index(lines, to) if to else len(lines)
            if a is None or b is None or b <= a:
                sys.exit(f"{key}: results section {frm!r} -> {to!r} not found ({a}, {b})")
            for i in range(a, b):
                toks = number_tokens(lines[i])
                for n, (pos, tok) in enumerate(toks, 1):
                    ln = lines[i]
                    st = max(0, pos - 60)
                    q = ln[st:pos + len(tok) + 60].strip()
                    claims.append({
                        "id": f"{key}:number:p{page_of[i]:02d}:L{i + 1:04d}:{n}", "paper": key, "type": "number",
                        "kind_label": None, "title": None,
                        "anchor": {"page": page_of[i], "line": i + 1, "section": section_of(heads, lines, i)},
                        "quote": q[:200], "value": tok, "depends_on": [], "refers_to": [], "numbers": [tok],
                        "tags": [], "paper_support": "not_applicable", "checks": [], "check_status": "unchecked",
                    })
    by_id = {c["id"]: c for c in claims}
    overrides = json.load(open(os.path.join(HERE, "overrides.json")))
    demote = {(o["from"], o["to"]) for o in overrides.get("demote_to_refers_to", [])}
    # dependencies
    assum_by_paper_line = {}
    for c in claims:
        if c["type"] == "assumption":
            assum_by_paper_line[(c["paper"], c["anchor"]["line"] - 1)] = c["id"]
    unresolved = []
    for cid, (key, i, end, btxt) in blocks.items():
        c = by_id[cid]
        refs = []
        flat = norm_ws(btxt)
        for m in REF_RE.finditer(flat):
            kind = m.group(1)
            labels = [m.group(2)] + REF_MORE_RE.findall(m.group(3) or "")
            # skip if this match is part of a "Part N ... KIND LABEL" cross reference
            pre = flat[max(0, m.start() - 28):m.start()]
            if "strict_part_refs" in DEV:
                if re.search(r"Part\s+[1-4](?:['’]s)?\s+$", pre):
                    continue
            elif re.search(r"Part\s+[1-4]\D{0,20}$", pre):
                continue
            for lab in labels:
                tgt = stmt_index.get((key, kind, lab))
                if tgt and tgt != cid:
                    refs.append(tgt)
                elif not tgt:
                    unresolved.append({"from": cid, "ref": f"{kind} {lab}"})
        for m in (PART_REF_STRICT_RE if "strict_part_refs" in DEV else PART_REF_RE).finditer(flat):
            pk = "P" + m.group(1)
            tgt = stmt_index.get((pk, m.group(2), m.group(3)))
            if tgt and tgt != cid:
                refs.append(tgt)
            elif not tgt:
                unresolved.append({"from": cid, "ref": f"Part {m.group(1)} {m.group(2)} {m.group(3)}"})
        for j in range(i, end):
            a = assum_by_paper_line.get((key, j))
            if a:
                refs.append(a)
        refs = sorted(set(refs), key=refs.index)
        if c["type"] in COMMENTARY:
            c["refers_to"] = refs
        else:
            c["depends_on"] = [r for r in refs if (cid, r) not in demote]
            c["refers_to"] = [r for r in refs if (cid, r) in demote]
    return data, claims, duplicates, unresolved


def attach_checks(data, claims, checks_path):
    spec = json.load(open(checks_path))
    by_id = {c["id"]: c for c in claims}
    sources = spec["sources"]
    errors = []
    new_claims = []
    for entry in spec["checks"]:
        src = sources[entry["source"]]
        chk = {"verdict": entry["verdict"], "repo": src["repo"], "commit": src["commit"],
               "path": entry.get("path", src["path"]), "target": entry["target"], "note": entry.get("note", "")}
        targets = []
        sel = entry["select"]
        if "claim" in sel:
            if sel["claim"] in by_id:
                targets.append(by_id[sel["claim"]])
            else:
                errors.append(f"{entry['target']}: claim {sel['claim']} not in ledger")
        elif "number" in sel:
            ns = sel["number"]
            hits = [c for c in claims if c["type"] == "number" and c["paper"] == ns["paper"]
                    and c["anchor"]["page"] == ns["page"] and c["value"] == ns["token"]
                    and (("context" not in ns) or ns["context"] in data[c["paper"]]["lines"][c["anchor"]["line"] - 1])]
            if not hits:
                errors.append(f"{entry['target']}: number {ns} matched no number claim")
            targets.extend(hits)
        elif "figure" in sel:
            fs = sel["figure"]
            lines = data[fs["paper"]]["lines"]
            page_of = data[fs["paper"]]["page_of"]
            cap = [i for i, ln in enumerate(lines) if ln.strip().startswith(fs["caption"])]
            if not cap:
                errors.append(f"{entry['target']}: caption {fs['caption']!r} not found")
                continue
            i = cap[0]
            cid = f"{fs['paper']}:figure_value:{entry['target']}"
            fc = by_id.get(cid)
            if not fc:
                fc = {"id": cid, "paper": fs["paper"], "type": "figure_value",
                      "kind_label": fs["caption"].rstrip(":"), "title": fs.get("what"),
                      "anchor": {"page": page_of[i], "line": i + 1, "section": None},
                      "quote": lines[i].strip()[:200], "value": fs["reading"], "depends_on": [], "refers_to": [],
                      "numbers": [], "tags": [], "paper_support": "not_applicable", "checks": [],
                      "check_status": "unchecked"}
                by_id[cid] = fc
                new_claims.append(fc)
            targets.append(fc)
        for t in targets:
            t["checks"].append(dict(chk))
    claims.extend(new_claims)
    for c in claims:
        v = [k["verdict"] for k in c["checks"]]
        if not v:
            c["check_status"] = "unchecked"
        elif "not_reproduced" in v:
            c["check_status"] = "not_reproduced"
        elif any(x in ("reproduced_exact", "reproduced_within_tolerance", "consistent") for x in v):
            c["check_status"] = "checked"
        elif "not_run" in v:
            c["check_status"] = "not_run"
        else:
            c["check_status"] = "pending"
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default=os.path.join(HERE, "papers"))
    ap.add_argument("--frozen-only", action="store_true")
    ap.add_argument("--out", default=HERE)
    args = ap.parse_args()
    deviations = set() if args.frozen_only else {"kind_only_nearby_label", "drop_heading_and_label_numbers", "strict_part_refs"}
    DEV.clear()
    DEV.update(deviations)
    data, claims, dups, unresolved = build(args.papers, deviations)
    errors = attach_checks(data, claims, os.path.join(HERE, "checks_map.json")) if not args.frozen_only else []
    if errors:
        print("\n".join(errors))
        sys.exit("check selectors failed")
    for c in claims:
        sec = data[c["paper"]]
        if c["anchor"]["section"] is None:
            c["anchor"]["section"] = section_of(sec["heads"], sec["lines"], c["anchor"]["line"] - 1)
    order = {"WP": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}
    claims.sort(key=lambda c: (order[c["paper"]], c["anchor"]["line"], c["type"] != "number", c["id"]))
    ledger = {
        "ledger_version": "1.0.0",
        "generated": "2026-12-05",
        "rules": "PREREGISTRATION.md (E1-E6), deviations: " + (", ".join(sorted(deviations)) or "none"),
        "sources": {k: {"file": f"papers/{v[0]}.pdf", "upstream_repo": UPSTREAM_REPO,
                        "upstream_commit": UPSTREAM_COMMIT, "pdf_sha256": v[2], "txt_sha256": v[3],
                        "pages": v[1]} for k, v in PAPERS.items()},
        "duplicates_skipped": dups,
        "unresolved_references": unresolved,
        "claims": claims,
    }
    suffix = "_frozen" if args.frozen_only else ""
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, f"ledger{suffix}.json"), "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if args.frozen_only:
        print(f"frozen-rule ledger: {len(claims)} claims")
        return
    cols = ["id", "paper", "type", "kind_label", "title", "page", "line", "section", "quote", "value",
            "numbers", "depends_on", "refers_to", "tags", "paper_support", "check_status", "check_links"]
    with open(os.path.join(args.out, "ledger.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for c in claims:
            links = [f"https://github.com/{k['repo']}/blob/{k['commit']}/{k['path']}#{k['target']}|{k['verdict']}" for k in c["checks"]]
            w.writerow([c["id"], c["paper"], c["type"], c["kind_label"] or "", c["title"] or "",
                        c["anchor"]["page"], c["anchor"]["line"], c["anchor"]["section"] or "",
                        c["quote"], c["value"] or "", " ; ".join(c["numbers"]), " ; ".join(c["depends_on"]),
                        " ; ".join(c["refers_to"]), " ; ".join(c["tags"]), c["paper_support"],
                        c["check_status"], " ; ".join(links)])
    with open(os.path.join(args.out, "edges.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["from", "to", "kind"])
        for c in claims:
            for t in c["depends_on"]:
                w.writerow([c["id"], t, "depends_on"])
            for t in c["refers_to"]:
                w.writerow([c["id"], t, "refers_to"])
    from collections import Counter
    print("claims:", len(claims), dict(Counter(c["type"] for c in claims)))
    print("check_status:", dict(Counter(c["check_status"] for c in claims)))
    print("duplicates skipped:", len(dups), "unresolved refs:", len(unresolved))


if __name__ == "__main__":
    main()
