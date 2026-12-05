#!/usr/bin/env python3
"""Independent completeness and precision checks for the claims ledger
(PREREGISTRATION.md section 6, tests S1-S3).

Shares no code with extract.py. Labels are re-found in text that pypdf
extracts from the PDFs (a different engine from pdftotext), page by page and
anywhere in a line. Numbers are re-found by a character-level scanner written
separately from extract.py's regular expressions. Needs: pypdf.

    python3 completeness.py [--papers DIR]

Writes completeness/report.json, completeness/label_second_pass.csv,
completeness/number_diff.csv, completeness/precision.csv, completeness/sample40.csv.
"""
import argparse
import csv
import json
import os
import random
import re
import unicodedata

from pypdf import PdfReader

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "completeness")
STEMS = {
    "WP": "genlayer-whitepaper-v2",
    "P1": "part-1-aggregate-disambiguation-systems",
    "P2": "part-2-adaptive-economic-disambiguation",
    "P3": "part-3-layered-formal-verification",
    "P4": "part-4-multi-agent-appeal-games",
}
KIND_WORDS = ["Mechanism Invariant", "Theorem", "Lemma", "Proposition", "Corollary", "Definition",
              "Remark", "Example", "Assumption", "Claim", "Conjecture", "Finding"]


def squash(s):
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if not ch.isspace())


# ---------------------------------------------------------------- S1 labels
def second_pass_labels(pdf_pages):
    """Every 'KIND LABEL (Title' or 'KIND LABEL. Capital' anywhere on a page."""
    # pypdf often drops the spaces inside a line, so whitespace is optional.
    kinds = "|".join(k.replace(" ", r"\s*") for k in KIND_WORDS)
    pat = re.compile(r"(?<![A-Za-z])(" + kinds + r")\s*((?:[A-Z]{1,2}\d*|\d+)(?:\.\d+)+)\s*(\(\s*[A-Z]|\.\s*[A-Z])")
    hits = []
    for pno, txt in enumerate(pdf_pages, 1):
        for m in pat.finditer(txt):
            kind = next(k for k in KIND_WORDS if squash(k) == squash(m.group(1)))
            ctx = txt[max(0, m.start() - 40):m.end() + 40].replace("\n", " ")
            hits.append((pno, kind, m.group(2), ctx))
    return hits


# --------------------------------------------------------------- S2 numbers
SECTIONS = {
    "WP": [("4 Optimistic Democracy: the implemented protocol", "7 Security: characterized failure modes and countermeasures"),
           ("A Protocol parameters (pinned revision)", "References")],
    "P1": [("3 Synthetic Results", "5 Discussion")],
    "P2": [("3 Results", "5 Discussion"), ("E.3 Numerical Examples: Exact, Not Bounds", "F Convergence Under Appeals"),
           ("S1 Numerical Validation Details", "S3 Reproducibility")],
    "P3": [("5 Case Study: Re-verification Against a Moving Protocol", "7 Related Work"), ("A Property Catalog", None)],
    "P4": [("3 Results", "5 Discussion"), ("S1 Deterministic Numerical Illustrations", "S2 Reproducibility")],
}
BLOCK_WORDS = ("Sections", "Section", "§", "Figure", "Fig.", "Table", "Appendix", "Part", "Theorem", "Lemma",
               "Proposition", "Corollary", "Definition", "Remark", "Example", "issue #", "#", "[",
               "Finding", "Findings", "Mechanism Invariant", "Invariant", "Invariants")


def is_heading(stripped):
    # a heading: section number or single capital / S-number, then a capital
    if not stripped or len(stripped) > 80 or ". . ." in stripped or stripped[-1] in ".,;":
        return False
    toks = stripped.split()
    if len(toks) < 2 or not toks[1][:1].isupper():
        return False
    head = toks[0]
    parts = head.split(".")
    first = parts[0]
    ok_first = first.isdigit() or (len(first) == 1 and first.isupper()) or (first[:1] == "S" and first[1:].isdigit() and len(first) > 1)
    return ok_first and all(p.isdigit() for p in parts[1:])


def scan_numbers(line):
    """Character-level scanner for rule E4 + deviation D2. Returns tokens."""
    stripped = line.strip()
    if stripped.isdigit():
        return []
    n = len(line)
    res = []
    lead_skip = -1
    if is_heading(stripped) and stripped.split()[0].replace(".", "").isdigit():
        lead_skip = line.index(stripped) + len(stripped.split()[0])
    i = 0
    while i < n:
        ch = line[i]
        if not ch.isdigit() or not ch.isascii():
            i += 1
            continue
        start = i
        j = i
        while j < n and line[j].isascii() and line[j].isdigit():
            j += 1
        kind = "int"
        # scientific 10−N / 10-N / 10^-N
        if line[start:j] == "10" and j < n and line[j] in "−-^":
            k = j + 1
            if line[j] == "^" and k < n and line[k] == "-":
                k += 1
            if k < n and line[k].isdigit():
                while k < n and line[k].isdigit():
                    k += 1
                j = k
                kind = "sci"
        if kind == "int":
            # thousands groups
            k = j
            grouped = False
            while k + 3 < n + 1 and k < n and line[k] == "," and line[k + 1:k + 4].isdigit() and len(line[k + 1:k + 4]) == 3 \
                    and (k + 4 >= n or not line[k + 4].isdigit()) and (j - start <= 3 or grouped):
                k += 4
                grouped = True
            if grouped:
                j = k
                kind = "grp"
            if j < n and line[j] == "." and j + 1 < n and line[j + 1].isdigit():
                k = j + 1
                while k < n and line[k].isdigit():
                    k += 1
                j = k
                kind = "dec" if kind == "int" else "grpdec"
            if j < n and line[j] == "e" and kind in ("int", "dec"):
                k = j + 1
                if k < n and line[k] in "−-":
                    k += 1
                if k < n and line[k].isdigit():
                    while k < n and line[k].isdigit():
                        k += 1
                    j = k
                    kind = "sci"
        mark = ""
        if j < n and line[j] in "%×":
            mark = line[j]
        tok = line[start:j] + mark
        end = j + len(mark)
        before = line[start - 1] if start > 0 else ""
        after = line[end] if end < n else ""
        i = end
        if start < lead_skip:
            continue
        if before.isascii() and (before.isalpha() or before == "_") and before:
            continue
        if before == "." and start >= 2 and line[start - 2].isascii() and line[start - 2].isalnum():
            continue
        if after and after.isascii() and (after.isalpha() or after == "_") and kind != "sci":
            continue
        if after == "." and end + 1 < n and line[end + 1].isascii() and line[end + 1].isalnum():
            continue
        left = line[:start].rstrip()
        if any(left.endswith(w) for w in BLOCK_WORDS):
            continue
        if kind == "int" and not mark and before == "(" and after == ")":
            continue
        if left.endswith("-") and len(left) >= 8 and left[-8:-4].isdigit() and left[-3:-1].isdigit():
            continue  # day of an ISO date
        if line[end:end + 1] == "-" and line[end + 1:end + 3].isdigit() and line[end + 3:end + 4] == "-":
            continue  # year of an ISO date
        if kind == "int" and not mark:
            v = int(tok)
            if 1900 <= v <= 2099 or v < 10:
                continue
        res.append(tok)
    return res


def section_lines(lines, frm, to):
    def last(t):
        idx = None
        for k, ln in enumerate(lines):
            if " ".join(ln.split()) == t:
                idx = k
        return idx
    a = last(frm)
    b = last(to) if to else len(lines)
    return range(a, b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default=os.path.join(HERE, "papers"))
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    ledger = json.load(open(os.path.join(HERE, "ledger.json"), encoding="utf-8"))
    claims = ledger["claims"]
    labelled = {(c["paper"], c["kind_label"]) for c in claims if c["kind_label"] and c["type"] not in ("property", "figure_value")}
    adjud = json.load(open(os.path.join(HERE, "completeness", "adjudication.json"), encoding="utf-8"))
    pdf_text = {}
    report = {"S1": {}, "S2": {}, "S3": {}}
    rows = []
    found_statements = set()
    for key, stem in STEMS.items():
        reader = PdfReader(os.path.join(args.papers, stem + ".pdf"))
        pages = [p.extract_text() or "" for p in reader.pages]
        pdf_text[key] = pages
        for pno, kind, lab, ctx in second_pass_labels(pages):
            kl = f"{kind} {lab}"
            in_ledger = (key, kl) in labelled
            verdict = "in_ledger" if in_ledger else adjud.get(f"{key}|{kl}|{pno}", "UNADJUDICATED")
            rows.append([key, pno, kl, verdict, ctx])
            if in_ledger or verdict.startswith("statement"):
                found_statements.add((key, kl))
    with open(os.path.join(OUT, "label_second_pass.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paper", "pdf_page", "label", "verdict", "context"])
        w.writerows(rows)
    second_distinct = {(r[0], r[2]) for r in rows}
    statements_second = found_statements
    covered = statements_second & labelled
    unadj = [r for r in rows if r[3] == "UNADJUDICATED"]
    missing_in_second = sorted(labelled - second_distinct)
    report["S1"] = {
        "second_pass_occurrences": len(rows),
        "second_pass_distinct_labels": len(second_distinct),
        "second_pass_statements": len(statements_second),
        "in_ledger": len(covered),
        "recall": round(len(covered) / len(statements_second), 4) if statements_second else None,
        "missed_statements": sorted(f"{p}|{k}" for p, k in statements_second - labelled),
        "unadjudicated_occurrences": len(unadj),
        "ledger_labels_not_seen_by_second_pass": [f"{p}|{k}" for p, k in missing_in_second],
        "ledger_labelled_total": len(labelled),
    }
    fz = os.path.join(HERE, "ledger_frozen.json")
    if os.path.exists(fz):
        frozen = {(c["paper"], c["kind_label"]) for c in json.load(open(fz, encoding="utf-8"))["claims"]
                  if c["kind_label"] and c["type"] not in ("property", "figure_value")}
        report["S1"]["frozen_rule_recall"] = round(len(statements_second & frozen) / len(statements_second), 4)
        report["S1"]["frozen_rule_missed"] = sorted(f"{p}|{k}" for p, k in statements_second - frozen)
    # P3 property catalog second pass: IDs on the catalog page of the PDF
    p3_ids = {c["kind_label"] for c in claims if c["type"] == "property"}
    cat_page = pdf_text["P3"][7]
    after = cat_page[cat_page.find("Property Catalog"):cat_page.find("Baselines and Artifacts")]
    seen = set(re.findall(r"(TypeOK|CR\d|S\d|Tribunal|L\d–L\d)\s+(?:Safety|Liveness|Pending)", after))
    report["S1"]["P3_catalog"] = {"second_pass_rows": len(seen), "ledger_rows": len(p3_ids),
                                  "missing": sorted(seen - p3_ids), "extra": sorted(p3_ids - seen)}

    # S2 numbers
    ledger_nums = {}
    for c in claims:
        if c["type"] == "number":
            ledger_nums.setdefault((c["paper"], c["anchor"]["line"]), []).append(c["value"])
    scan = {}
    for key, stem in STEMS.items():
        lines = open(os.path.join(args.papers, stem + ".txt"), encoding="utf-8").read().split("\n")
        lines = [ln.replace("\f", "") for ln in lines]
        for frm, to in SECTIONS[key]:
            for i in section_lines(lines, frm, to):
                toks = scan_numbers(lines[i])
                if toks:
                    scan[(key, i + 1)] = toks
    diffs = []
    agree = 0
    total_scan = sum(len(v) for v in scan.values())
    total_ledger = sum(len(v) for v in ledger_nums.values())
    for k in sorted(set(scan) | set(ledger_nums)):
        a, b = scan.get(k, []), ledger_nums.get(k, [])
        if a == b:
            agree += len(a)
        else:
            diffs.append([k[0], k[1], " ".join(b), " ".join(a)])
            agree += sum(min(a.count(t), b.count(t)) for t in set(a))
    with open(os.path.join(OUT, "number_diff.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paper", "line", "ledger_tokens", "second_scanner_tokens"])
        w.writerows(diffs)
    report["S2"] = {"second_scanner_tokens": total_scan, "ledger_number_claims": total_ledger,
                    "agreeing_tokens": agree, "recall": round(agree / total_scan, 4) if total_scan else None,
                    "lines_with_disagreement": len(diffs)}

    # S3 precision against pypdf page text
    prec_rows = []
    ok_lab = ok_num = n_lab = n_num = 0
    squashed = {k: [squash(t) for t in v] for k, v in pdf_text.items()}
    for c in claims:
        if c["type"] in ("number",) or (c["kind_label"] and c["type"] != "figure_value"):
            pg = c["anchor"]["page"]
            pages = squashed[c["paper"]]
            if c["type"] == "number":
                q = c["quote"]
                pos = q.find(c["value"])
                word = re.findall(r"[A-Za-z]{3,}", q[:pos])
                needle_alts = [squash((word[-1] + " " if word else "")), ""]
                needles = [squash(word[-1]) + squash(c["value"]) if word else squash(c["value"]), squash(c["value"])]
                hit = needles[0] in pages[pg - 1]
                loose = needles[1] in pages[pg - 1]
                n_num += 1
                ok_num += hit or loose
                where = [i + 1 for i, p in enumerate(pages) if needles[0] in p]
                prec_rows.append([c["id"], pg, "strict" if hit else ("token_only" if loose else "MISS"), where[:5], c["quote"][:80]])
            else:
                # first layout column of the quote only (pypdf may place a
                # right-hand math column elsewhere on the page)
                needle = squash(re.split(r"\s{3,}", c["quote"])[0])[:25]
                hit = needle in pages[pg - 1]
                if not hit and c["type"] == "property":
                    hit = squash(c["kind_label"]) in pages[pg - 1]
                n_lab += 1
                ok_lab += hit
                where = [i + 1 for i, p in enumerate(pages) if needle in p]
                prec_rows.append([c["id"], pg, "strict" if hit else "MISS", where[:5], c["quote"][:80]])
    with open(os.path.join(OUT, "precision.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "stated_page", "result", "pages_where_found", "quote"])
        w.writerows(prec_rows)
    report["S3"] = {"labelled_checked": n_lab, "labelled_on_stated_page": ok_lab,
                    "labelled_rate": round(ok_lab / n_lab, 4),
                    "numbers_checked": n_num, "numbers_on_stated_page": ok_num,
                    "numbers_rate": round(ok_num / n_num, 4),
                    "numbers_strict_with_preceding_word": sum(1 for r in prec_rows if r[2] == "strict" and ":number:" in r[0])}
    rng = random.Random(20261205)
    pool = sorted(c["id"] for c in claims if c["type"] != "figure_value")
    sample = rng.sample(pool, 40)
    byid = {c["id"]: c for c in claims}
    with open(os.path.join(OUT, "sample40.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "paper", "pdf_page", "quote", "pypdf_on_stated_page"])
        pr = {r[0]: r[2] for r in prec_rows}
        for sid in sample:
            c = byid[sid]
            if sid not in pr:
                needle = squash(c["quote"])[:25]
                pr[sid] = "strict" if needle in squashed[c["paper"]][c["anchor"]["page"] - 1] else "MISS"
            w.writerow([sid, c["paper"], c["anchor"]["page"], c["quote"][:120], pr[sid]])
    report["sample40"] = {"seed": 20261205, "ids": sample,
                          "pypdf_on_stated_page": sum(1 for s in sample if pr[s] != "MISS")}
    with open(os.path.join(OUT, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(report, indent=1, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main()
