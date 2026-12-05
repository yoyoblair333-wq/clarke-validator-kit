"""Integer scoring shared by the contract and the offline analysis. contracts/self_report.py embeds everything from
"S = 1_000_000" to the end of this file verbatim (tests/test_contract.py checks it)."""
S = 1_000_000
CONF_SET = (50, 60, 70, 80, 90, 95, 99)


def p_yes_ppm(label: int, conf: int) -> int:
    """Stated probability of 'yes' in ppm: conf if the label is yes, 100 - conf if no."""
    c = conf * 10_000
    return c if label == 1 else S - c


def table(rows):
    """rows: list of (gold, label, conf). -> dict of exact integer scores."""
    n = len(rows)
    correct = sum(1 for g, l, c in rows if g == l)
    brier_num = sum((p_yes_ppm(l, c) - g * S) ** 2 for g, l, c in rows)
    bins = []
    ece_num = 0
    for b in CONF_SET:
        sel = [(g, l) for g, l, c in rows if c == b]
        nb = len(sel)
        cb = sum(1 for g, l in sel if g == l)
        if nb:
            ece_num += abs(cb * S - nb * b * 10_000)
        bins.append([b, nb, cb])
    return {"n": n, "correct": correct, "brier_num": brier_num,
            "brier_ppm": brier_num // (n * S) if n else -1,
            "ece_num": ece_num, "ece_ppm": ece_num // n if n else -1, "bins": bins}


def sp_label(yes: int, share_sum: int, leader: int) -> int:
    """Surprisingly popular answer for a binary question (Prelec et al. 2017): yes is chosen iff its
    actual share exceeds its mean predicted share, i.e. yes/n > share_sum/(100 n). Tie keeps leader."""
    if 100 * yes > share_sum:
        return 1
    if 100 * yes < share_sum:
        return 0
    return leader


def parse_score_text(text: str):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "SRS-SCORE v1":
        raise ValueError("header must be SRS-SCORE v1")
    out = []
    for ln in lines[1:]:
        if not ln.strip():
            continue
        f = ln.split()
        if len(f) != 6 or f[0] not in ("L", "V"):
            raise ValueError("bad line: " + ln[:60])
        item = f[1]
        g, l, c, s = (int(x) for x in f[2:])
        if g not in (0, 1) or l not in (0, 1):
            raise ValueError("gold and label must be 0 or 1")
        if c not in CONF_SET:
            raise ValueError("conf must be a bucket")
        if not (0 <= s <= 100) or s % 10:
            raise ValueError("share must be 0..100 in steps of 10")
        out.append((f[0], item, g, l, c, s))
    return out


def score_rows(recs):
    leader = [(g, l, c) for r, _, g, l, c, _ in recs if r == "L"]
    seats = [(g, l, c) for _, _, g, l, c, _ in recs]
    items = {}
    order = []
    for r, it, g, l, c, s in recs:
        if it not in items:
            items[it] = {"gold": g, "n": 0, "yes": 0, "share_sum": 0, "leader": -1}
            order.append(it)
        d = items[it]
        if d["gold"] != g:
            raise ValueError("gold differs within item " + it)
        d["n"] += 1
        d["yes"] += l
        d["share_sum"] += s
        if r == "L":
            if d["leader"] != -1:
                raise ValueError("two leader lines for item " + it)
            d["leader"] = l
    per_item = []
    for it in order:
        d = items[it]
        if d["leader"] == -1:
            raise ValueError("no leader line for item " + it)
        per_item.append([it, d["gold"], d["n"], d["yes"], d["share_sum"], d["leader"],
                         sp_label(d["yes"], d["share_sum"], d["leader"])])
    return {"leader": table(leader), "seats": table(seats), "items": per_item,
            "leader_correct": sum(1 for x in per_item if x[5] == x[1]),
            "sp_correct": sum(1 for x in per_item if x[6] == x[1]),
            "sp_flips": sum(1 for x in per_item if x[6] != x[5])}
