#!/usr/bin/env python3
"""Draws docs/telegram-incident.svg from a real run of glv-autopilot against the
test suite's simulated host and fake Telegram server (nothing leaves 127.0.0.1).
The message text in the picture is exactly what the code sent.

    python3 -I tools/glv-autopilot/docs/make_chat_svg.py
"""
import html
import io
import os
import re
import sys
import tempfile
import textwrap

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.dirname(HERE)
sys.path[:0] = [TOOL, os.path.join(TOOL, "tests"), os.path.join(TOOL, "..", "glv-doctor"),
                os.path.join(TOOL, "..", "glv-doctor", "tests")]

import aphost  # noqa: E402
import glv_autopilot as ap  # noqa: E402
from fake_telegram import TOKEN, FakeTelegram  # noqa: E402

CHAT = 424242


def conversation():
    tg = FakeTelegram()
    try:
        cfg = ap.Config(None, {("telegram", "chat_id"): CHAT, ("telegram", "api_base"): tg.base,
                               ("autopilot", "state_dir"): tempfile.mkdtemp(),
                               ("autopilot", "label"): "clarke-1"})
        h = aphost.APHost("incident")
        t = [float(aphost.NOW)]
        clock = lambda: t[0]  # noqa: E731

        def sleep(s):
            t[0] += s
        p = ap.Autopilot(cfg, h, ap.Telegram(tg.base, TOKEN), clock=clock, sleep=sleep,
                         executor=h.apply, out=io.StringIO())
        p.poll(0)
        p.tick()
        code = re.search(r"Reply YES (\w{4})", tg.sent[-1][1]).group(1)
        t[0] += 95
        reply = "YES " + code
        tg.push(CHAT, reply, t[0])
        n = len(tg.sent)
        p.poll(0)
        msgs = [("bot", x) for _, x in tg.sent[:n]] + [("me", reply)] + [("bot", x) for _, x in tg.sent[n:]]
        return msgs
    finally:
        tg.close()


def svg(msgs, width=560):
    wrap, lh, pad, y = 58, 17, 12, 64
    parts = []
    for who, text in msgs:
        lines = []
        for para in text.split("\n"):
            ind = " " * (len(para) - len(para.lstrip()))
            lines += textwrap.wrap(para.strip(), wrap, initial_indent=ind,
                                   subsequent_indent=ind + ("  " if ind else ""),
                                   break_on_hyphens=False) or [""]
        bw = min(width - 90, max(60, 7.2 * max(len(x) for x in lines) + 2 * pad))
        bh = len(lines) * lh + 2 * pad - 4
        x = 18 if who == "bot" else width - 18 - bw
        fill = "#ffffff" if who == "bot" else "#dcf8c6"
        parts.append('<rect x="%d" y="%d" width="%d" height="%d" rx="12" fill="%s" stroke="#d0d7de"/>'
                     % (x, y, bw, bh, fill))
        for i, ln in enumerate(lines):
            weight = ' font-weight="700"' if (i == 0 and who == "bot" and ln.startswith("PROBLEM")) else ""
            parts.append('<text x="%d" y="%d"%s>%s</text>' % (x + pad, y + pad + 10 + i * lh, weight,
                                                             html.escape(ln)))
        y += bh + 14
    head = ('<rect width="%d" height="48" fill="#2aabee"/><text x="18" y="30" fill="#fff" '
            'font-size="16" font-weight="700">glv-autopilot bot</text><text x="%d" y="30" fill="#e8f6fd" '
            'font-size="12" text-anchor="end">simulated host, fake Telegram</text>' % (width, width - 18))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
            'font-family="DejaVu Sans Mono, Menlo, Consolas, monospace" font-size="12" fill="#1f2328" xml:space="preserve">'
            '<rect width="100%%" height="100%%" fill="#e6ebee"/>%s%s</svg>\n'
            % (width, y + 6, width, y + 6, head, "".join(parts)))


if __name__ == "__main__":
    out = os.path.join(HERE, "telegram-incident.svg")
    with open(out, "w") as fh:
        fh.write(svg(conversation()))
    print("wrote", out)
