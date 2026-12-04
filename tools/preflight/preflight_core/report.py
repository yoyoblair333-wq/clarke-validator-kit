"""Render a preflight result as Markdown, JSON and an SVG chart (standard library only)."""
import html
import json

from .analyze import VERDICT_ORDER
from .live import EXPLORER

# Status colours (good / warning / critical) from the dataviz reference palette; each is paired
# with a symbol and a label, so colour never carries the meaning alone.
GOOD, WARN, CRIT = "#0aac23", "#fbb315", "#dc3c3d"
SYMBOL = {"STALLS": "\u2715", "UNRELIABLE": "\u2715", "UNUSABLE": "!", "ROTATES": "\u21bb",
          "ROLLS BACK": "\u2193", "PASSES": "\u2713"}


def _pct(x):
    return "n/a" if x is None else "%.0f%%" % (100 * x)


def _s(x, fmt="%.1f"):
    return "n/a" if x is None else fmt % x


def _fee(x):
    return "n/a" if x is None else "%.1f" % (x / 1e12)


def _tx_link(h):
    return "[`%s…`](%s/tx/%s)" % (h[:10], EXPLORER, h)


def _md_cell(x):
    return str(x).replace("|", "\\|").replace("\n", " ")


def overall_line(cases, unit="inputs"):
    """The one-sentence answer at the top of a report."""
    worst = {}
    for c in cases:
        worst.setdefault(c["verdict"], []).append(c["case"])
    n = len(cases)
    if not n:
        return "No inputs were run."
    bad = len(worst.get("STALLS", [])) + len(worst.get("UNRELIABLE", []))
    parts = []
    for v in VERDICT_ORDER:
        if v in worst:
            parts.append("%d %s" % (len(worst[v]), v))
    if bad:
        head = "%d of %d %s will likely stall or fail to agree" % (bad, n, unit)
    elif n == 1:
        head = "The one %s tried reached agreement" % unit.rstrip("s")
    else:
        head = "All %d %s reached agreement" % (n, unit)
    return "%s (%s)." % (head, ", ".join(parts))


def markdown(meta, cases, findings):
    out = []
    w = out.append
    w("# preflight report: %s" % meta.get("name", "run"))
    w("")
    w("**%s**" % overall_line(cases, meta.get("unit", "inputs")))
    w("")
    where = ""
    if meta.get("address"):
        where = " Deployed at [`%s`](%s/address/%s) in transaction %s." % (
            meta["address"], EXPLORER, meta["address"], _tx_link(meta["deploy_tx"]))
    w("Network: %s. Contract source SHA-256 `%s…`.%s %d run(s) per input by default, %d transactions in "
      "total, sent %s to %s (UTC)." % (
          meta.get("network", "studionet"), meta.get("source_sha256", "?")[:16], where,
          meta.get("runs", 0), sum(c["n"] for c in cases), meta.get("first_sent", "?"),
          meta.get("last_sent", "?")))
    if meta.get("note"):
        w("")
        w(meta["note"])
    w("")
    w("## Summary")
    w("")
    w("| Input | Method | Verdict | Agreed in round 1 | Accepted | Mean rounds | Idle seats "
      "| Distinct accepted outputs | Decided, median s | Fee, mean ×10¹² |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for c in cases:
        lo, hi = c["round1_ci"]
        ci = "" if lo is None else " [%d–%d%%]" % (round(100 * lo), round(100 * hi))
        w("| %s | `%s` | %s %s | %d/%d%s | %d/%d | %s | %s | %d | %s | %s |" % (
            _md_cell(c["case"]), c["method"], SYMBOL[c["verdict"]], c["verdict"],
            c["round1_agreed"], c["n"], ci, c["accepted"], c["n"], _s(c["rounds_mean"], "%.2f"),
            _pct(c["idle_share"]), c["distinct_accepted_outputs"], _s(c["t_decided_median"]),
            _fee(c["fee_mean"])))
    w("")
    w("Brackets are 95% Wilson intervals: with a few runs per input they are wide, so read a "
      "clean result as \"no problem seen\", not as proof. Idle seats are validator seats that "
      "had not voted when the round was decided.")
    w("")
    w("![Outcome of every run, per input](chart.svg)")
    w("")
    w("## Static findings")
    w("")
    if findings:
        w("| Line | Method | Principle | Rule | Severity | Finding |")
        w("|---|---|---|---|---|---|")
        for f in findings:
            w("| %d | `%s` | `%s` | %s | %s | %s |" % (f["line"], f["method"], f["principle"],
                                                    f["rule"], f["severity"], f["title"]))
    else:
        w("No risky pattern found by `preflight lint`.")
    w("")
    for c in cases:
        w("## %s %s: %s" % (SYMBOL[c["verdict"]], _md_cell(c["case"]), c["verdict"]))
        w("")
        w("**%s**" % c["explanation"])
        w("")
        w("- Method `%s`, arguments `%s`" % (c["method"], _short_json(c["args"])))
        w("- Principles in this method: %s" % (", ".join("`%s`" % p for p in c["principles"])
                                                 or "none found"))
        w("- Outcomes: %s; rounds used: mean %s, max %s" % (
            ", ".join("%s %d" % (k, v) for k, v in sorted(c["outcomes"].items())),
            _s(c["rounds_mean"], "%.2f"), c["rounds_max"]))
        seats = c["seats"]
        w("- Validator seats over all rounds: %d agree, %d disagree, %d idle, %d timeout "
          "(%s idle)" % (seats.get("agree", 0), seats.get("disagree", 0), seats.get("idle", 0),
                         seats.get("timeout", 0), _pct(c["idle_share"])))
        w("- Decided in a median %s s (p90 %s s); finalized in a median %s s; fee %s ×10¹² "
          "base units on average (%s rounds' worth)" % (
              _s(c["t_decided_median"]), _s(c["t_decided_p90"]), _s(c["t_finalized_median"]),
              _fee(c["fee_mean"]), _s(c["fee_rounds_equiv"])))
        w("")
        w("Leader outputs proposed (all rounds, most common first):")
        w("")
        for o in c["proposed_outputs"]:
            w("- %d× `%s`" % (o["runs"], _md_cell(o["output"])))
        w("")
        if c["models"]:
            w("| Validator model | Agree | Disagree | Idle | Timeout |")
            w("|---|---|---|---|---|")
            for m, v in c["models"].items():
                w("| `%s` | %d | %d | %d | %d |" % (m, v.get("agree", 0), v.get("disagree", 0),
                                                   v.get("idle", 0), v.get("timeout", 0)))
            w("")
        if c["fixes"]:
            w("What to change:")
            w("")
            for i, f in enumerate(c["fixes"], 1):
                tag = "%s: " % f["rule"] if f["rule"] else ""
                ev = " Evidence: %s." % f["evidence"] if f["evidence"] else ""
                w("%d. %s%s%s" % (i, tag, f["fix"], ev))
            w("")
        w("Transactions: " + ", ".join(_tx_link(h) for h in c["txs"]))
        w("")
    return "\n".join(out).rstrip() + "\n"


def _short_json(v, limit=120):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= limit else s[:limit - 1] + "…"


def svg_chart(cases, title="Outcome of every run, per input"):
    """Horizontal stacked bars: per input, runs agreed in round 1 / after a new leader / never."""
    longest = max((min(len(c["case"]), 40) for c in cases), default=10)
    row_h, bar_w, right_w = 30, 300, 270
    label_w = max(230, int(7.4 * longest) + 28)
    top = 64
    width = label_w + bar_w + right_w
    height = top + row_h * len(cases) + 16
    maxn = max((c["n"] for c in cases), default=1) or 1
    e = html.escape
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
        'role="img" aria-labelledby="t">' % (width, height, width, height),
        "<title id=\"t\">%s</title>" % e(title),
        "<style>"
        ".bg{fill:#ffffff}.tx{fill:#191919;font:13px system-ui,-apple-system,Segoe UI,sans-serif}"
        ".mu{fill:#666666;font:12px system-ui,-apple-system,Segoe UI,sans-serif}"
        ".gap{stroke:#ffffff;stroke-width:2}"
        "@media (prefers-color-scheme: dark){.bg{fill:#191919}.tx{fill:#efefef}.mu{fill:#9c9c9c}"
        ".gap{stroke:#191919}}"
        "</style>",
        '<rect class="bg" width="100%" height="100%"/>',
        '<text class="tx" x="12" y="22" font-weight="600">%s</text>' % e(title),
    ]
    legend = [(GOOD, "\u2713 agreed in round 1"), (WARN, "\u21bb agreed after a new leader"),
              (CRIT, "\u2715 not accepted")]
    x = 12
    for color, text in legend:
        parts.append('<rect x="%d" y="34" width="12" height="12" rx="2" fill="%s"/>' % (x, color))
        parts.append('<text class="mu" x="%d" y="45">%s</text>' % (x + 17, e(text)))
        x += 17 + 7 * len(text) + 22
    for i, c in enumerate(cases):
        y = top + i * row_h
        label = c["case"] if len(c["case"]) <= 40 else c["case"][:39] + "\u2026"
        parts.append('<text class="tx" x="12" y="%d">%s</text>' % (y + 15, e(label)))
        r1 = c["round1_agreed"]
        later = c["accepted"] - min(r1, c["accepted"])
        never = c["n"] - c["accepted"]
        x0 = label_w
        for count, color, what in ((r1, GOOD, "agreed in round 1"),
                                   (later, WARN, "agreed after a new leader"),
                                   (never, CRIT, "not accepted")):
            if not count:
                continue
            wd = bar_w * count / maxn
            parts.append('<rect class="gap" x="%.1f" y="%d" width="%.1f" height="20" rx="3" '
                         'fill="%s"><title>%s: %d of %d runs %s</title></rect>'
                         % (x0, y, wd, color, e(c["case"]), count, c["n"], what))
            x0 += wd
        parts.append('<text class="mu" x="%d" y="%d">%s %s · %d/%d round 1 · %.1f rounds</text>'
                     % (label_w + bar_w + 12, y + 15, SYMBOL[c["verdict"]], e(c["verdict"]),
                        r1, c["n"], c["rounds_mean"] or 0))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
