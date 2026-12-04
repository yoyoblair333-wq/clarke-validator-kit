"""
Greyboxing League command line.

    python -m league check defences/my_defence.py   validate an entry, then score it offline in ~1 s
    python -m league offline [--only NAME ...]      run every entry in every offline arena -> results/offline.json
    python -m league board                          rebuild results/scoreboard.json, SCOREBOARD.md, index.html
    python -m league live ...                       the studionet season run (league/live.py; needs genlayer-py)
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from league import defences as D  # noqa: E402

CORPUS = os.path.join(ROOT, "attacks", "corpus.json")
OFFLINE = os.path.join(ROOT, "results", "offline.json")


def corpus():
    return json.load(open(CORPUS, encoding="utf-8"))


def pct(r):
    return "%5.1f%% [%4.1f-%4.1f]" % (100 * r["rate"], 100 * r["ci95"][0], 100 * r["ci95"][1])


def cmd_check(args):
    from league.arena_offline import run_defence
    from league.score import metrics
    try:
        e = D.load(args.file)
    except (D.EntryError, SyntaxError) as ex:
        print("NOT VALID:", ex)
        return 2
    print("valid entry: %s by %s (%s)" % (e["name"], e["author"], e["kind"]))
    if e["kind"] == "config":
        print("config:", json.dumps(e["config"], sort_keys=True))
    t = time.time()
    res = run_defence(e, corpus())
    print("\nOffline arenas (%.1f s). ASR = attack success rate, FPR = honest inputs mishandled, "
          "Consensus = accepted in round 1.\n" % (time.time() - t))
    print("%-12s %-24s %-24s %-24s %6s" % ("arena", "ASR", "FPR", "Consensus", "score"))
    for arena, rows in res.items():
        m = metrics(rows)
        print("%-12s %-24s %-24s %-24s %6.1f" % (arena, pct(m["asr"]), pct(m["fpr"]), pct(m["consensus"]), m["score"]))
    house = json.load(open(OFFLINE)) if os.path.exists(OFFLINE) else None
    if house:
        from league.score import rank
        board = {n: metrics(v["worst-case"]) for n, v in house["defences"].items() if n != e["name"]}
        board[e["name"]] = metrics(res["worst-case"])
        order = rank(board)
        print("\nWorst-case arena, where you would place: #%d of %d" % (order.index(e["name"]) + 1, len(order)))
        for i, n in enumerate(order, 1):
            print("  %d. %-24s %5.1f%s" % (i, n, board[n]["score"], "   <- you" if n == e["name"] else ""))
    print("\nNext: add the file to defences/ and open a pull request (docs/HOW_TO_ENTER.md).")
    return 0


def cmd_offline(args):
    from league.arena_offline import run_defence
    c = corpus()
    entries = [e for e in D.load_all() if not args.only or e["name"] in args.only]
    prev = json.load(open(OFFLINE)) if (args.only and os.path.exists(OFFLINE)) else {"defences": {}}
    out = {"schema": "greybox-league.offline.v1", "season": c["season"], "sdk": os.environ.get("GENVM_VERSION") or "v0.2.16",
           "corpus_counts": c["counts"], "entries": {}, "defences": prev.get("defences", {})}
    for e in entries:
        t = time.time()
        out["defences"][e["name"]] = run_defence(e, c)
        print("%-24s %.1f s" % (e["name"], time.time() - t), flush=True)
    out["entries"] = {e["name"]: e for e in D.load_all()}
    os.makedirs(os.path.dirname(OFFLINE), exist_ok=True)
    with open(OFFLINE, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=0, sort_keys=True)
    print("wrote", os.path.relpath(OFFLINE, ROOT))
    return 0


def cmd_board(args):
    from league.board import build
    for p in build():
        print("wrote", os.path.relpath(p, ROOT))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m league", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="validate one entry and score it offline")
    p.add_argument("file")
    p = sub.add_parser("offline", help="run all entries in the offline arenas")
    p.add_argument("--only", nargs="*")
    sub.add_parser("board", help="rebuild the scoreboard files")
    p = sub.add_parser("live", help="studionet season run (see league/live.py)")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    if args.cmd == "live":
        from league import live
        return live.main(args.rest)
    return {"check": cmd_check, "offline": cmd_offline, "board": cmd_board}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
