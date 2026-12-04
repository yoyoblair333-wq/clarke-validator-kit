#!/usr/bin/env python3
"""Build the one-page summary (summary.pdf, plus summary.png for the README) from the study's data files.

    data/requirements.json     the requirement -> status matrix (README section 2)
    data/census_summary.json   cohort sizes (README section 4)
    data/census_features.csv   feature counts

Usage: python scripts/make_summary.py
"""
import csv
import json
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
URL = "https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/research/legal-enforceability"

STATUS_COLOR = {"MET": "#1f7a4d", "DESIGN": "#2b6cb0", "PARTLY": "#b7791f", "MISSED": "#c53030", "OPEN": "#6b46c1"}
STATUS_WORD = {"MET": "met", "DESIGN": "by design", "PARTLY": "partly", "MISSED": "missed", "OPEN": "open"}


def load():
    req = json.load(open(os.path.join(ROOT, "data", "requirements.json")))
    summ = json.load(open(os.path.join(ROOT, "data", "census_summary.json")))
    feats = list(csv.DictReader(open(os.path.join(ROOT, "data", "census_features.csv"))))
    return req, summ, feats


def tally(rows, key):
    out = {}
    for r in rows:
        out[r[key]] = out.get(r[key], 0) + 1
    return out


def build_pdf(path):
    req, summ, feats = load()
    rows = req["rows"]
    s = ParagraphStyle("b", fontName="Helvetica", fontSize=7.6, leading=9.4)
    small = ParagraphStyle("s", parent=s, fontSize=6.6, leading=8.0, textColor=colors.HexColor("#444444"))
    h1 = ParagraphStyle("h1", parent=s, fontName="Helvetica-Bold", fontSize=13.5, leading=16)
    h2 = ParagraphStyle("h2", parent=s, fontName="Helvetica-Bold", fontSize=8.6, leading=11, spaceBefore=3)
    warn = ParagraphStyle("w", parent=s, fontSize=7.2, leading=8.8, backColor=colors.HexColor("#fff5e6"),
                          borderColor=colors.HexColor("#d58a16"), borderWidth=0.6, borderPadding=3)
    story = [
        Paragraph("Can a GenLayer verdict hold up in court?", h1),
        Paragraph("A requirement-by-requirement map of AI-jury decisions against arbitration, AI and consumer law. "
                  "3books / ForeignRiches Capital, Clarke validator operator. December 4, 2026.", small),
        Spacer(1, 4),
        Paragraph("<b>Educational research, not legal advice.</b> Jurisdictions vary; no court has ruled on a GenLayer "
                  "verdict. The model clause in the full report is illustrative only. Talk to a qualified lawyer.", warn),
        Spacer(1, 5),
        Paragraph("<b>Answer.</b> Not as an arbitral award on its own: arbitration law expects arbitrators who are persons, "
                  "disclose conflicts, hear both sides, and sign a reasoned award with a seat. A verdict holds up today as "
                  "<b>contractual performance</b> and possibly as an <b>expert determination</b>. The route to an enforceable "
                  "award is a <b>hybrid</b>: a named human arbitrator who adopts the on-chain verdict and signs it. In the EU, AI "
                  "used in alternative dispute resolution is high-risk from 2 December 2027.", s),
        Paragraph("Requirement by requirement", h2),
    ]
    data = [[Paragraph("<b>Requirement</b>", s), Paragraph("<b>Stock flow</b>", s), Paragraph("<b>With checklist</b>", s)]]
    for r in rows:
        cells = [Paragraph(r["requirement"], s)]
        for k in ("stock", "with_checklist"):
            st = r[k]
            extra = f" ({r['item']})" if k == "with_checklist" and st not in ("MISSED",) else ""
            cells.append(Paragraph(f"<font color='{STATUS_COLOR[st]}'><b>{STATUS_WORD[st]}</b></font>{extra}", s))
        data.append(cells)
    t = Table(data, colWidths=[300, 80, 128])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#c8c8c8")),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2)]))
    story.append(t)
    ts, tc = tally(rows, "stock"), tally(rows, "with_checklist")
    story.append(Paragraph(
        f"Stock flow: {ts.get('MET', 0)} met, {ts.get('PARTLY', 0)} partly, {ts.get('MISSED', 0)} missed, "
        f"{ts.get('OPEN', 0)} open. With the checklist: {tc.get('MET', 0) + tc.get('DESIGN', 0)} met, "
        f"{tc.get('PARTLY', 0)} partly, {tc.get('MISSED', 0)} missed.", small))
    story.append(Paragraph("Design checklist for Intelligent Contracts", h2))
    story.append(Paragraph(
        "<b>C1</b> both parties accept the same terms hash &nbsp; <b>C2</b> both sides can file &nbsp; <b>C3</b> reasons stored "
        "with the verdict &nbsp; <b>C4</b> evidence and prompt hashed &nbsp; <b>C5</b> Finalized = the decision; appeal is a "
        "recount, add review if wanted &nbsp; <b>C6</b> a named neutral human can confirm or replace it &nbsp; <b>C7</b> filing "
        "deadline &nbsp; <b>C8</b> law, seat, consumer opt-out, excluded claims. Kit tools: Transaction Autopsy (replay), "
        "ai-audit-trail (records).", s))
    story.append(Paragraph(
        f"Studionet today: {summ['cohort_sources']:,} LLM dispute contracts", h2))
    f = {r["feature"]: r for r in feats}
    pct = lambda k: f"{100 * float(f[k]['share_of_cohort']):.0f}%"
    story.append(Paragraph(
        f"Static scan of {summ['corpus_sources']:,} contract sources ({summ['cohort_sources_deployed']:,} of the cohort deployed, "
        f"{summ['cohort_deployers']} deployers). Reasons stored {pct('reasons')}; deadline {pct('deadline')}; filing method "
        f"{pct('respond')} (half open to both sides); evidence hashed {pct('evidence_hash')}; own appeal {pct('appeal')}; "
        f"terms hash {pct('consent')}; human path {pct('human')}; law, seat or opt-out <b>{pct('forum')}</b>. "
        f"All four core items: <b>{summ['all_four_core_features']}</b> sources from {summ['all_four_core_features_deployers']} "
        f"deployers; all eight: <b>{summ['all_eight_features']}</b>.", s))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "Primary sources: New York Convention 1958; UNCITRAL Model Law (2006); 9 U.S.C. §§ 2, 9, 10, 402; Cal. CCP §§ 1280-1286.2; "
        "Regulation (EU) 2024/1689 and 2026/1744; Directives 93/13 and 2013/11; Arbitration Act 1996; Law Commission, Smart legal "
        "contracts (2021); UKJT Digital Dispute Resolution Rules; Hall Street; Cable Connection; Armendariz; Fit Tech; Berman; "
        "Heckman; Coinbase v. Suski; Quoine v B2C2; Payward v Chechetkin. One reported case (Mexico, Kleros) not verified.", small))
    story.append(Paragraph(f"Full report, data and code: {URL}", small))
    doc = SimpleDocTemplate(path, pagesize=letter, leftMargin=48, rightMargin=48, topMargin=40, bottomMargin=36,
                            title="Can a GenLayer verdict hold up in court?", author="3books / ForeignRiches Capital")
    doc.build(story)


def build_png(pdf_path, png_path):
    """Render page 1 of the PDF for the README, if pdftoppm is available."""
    import shutil
    import subprocess
    if shutil.which("pdftoppm"):
        base = png_path[:-4]
        subprocess.run(["pdftoppm", "-png", "-r", "110", "-singlefile", pdf_path, base], check=True)
        try:   # trim the empty bottom of the page for the README image
            from PIL import Image, ImageChops
            im = Image.open(png_path).convert("RGB")
            box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
            if box:
                im.crop((max(0, box[0] - 30), max(0, box[1] - 30), min(im.width, box[2] + 30),
                         min(im.height, box[3] + 30))).save(png_path)
        except ImportError:
            pass


if __name__ == "__main__":
    pdf = os.path.join(ROOT, "summary.pdf")
    build_pdf(pdf)
    build_png(pdf, os.path.join(ROOT, "summary.png"))
    print("wrote", os.path.relpath(pdf), "and summary.png")
