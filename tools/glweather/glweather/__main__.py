"""glweather - LLM provider weather for GenLayer.

    python -m glweather refresh     read new studionet receipts (read-only; polite; custom User-Agent)
    python -m glweather status      fetch provider status histories directly (Statuspage JSON) where reachable
    python -m glweather analyze     run the pre-registered detector + correlator -> data/summary.json, data/weather.json
    python -m glweather dashboard   build dashboard/index.html (static, self-contained)
    python -m glweather crosscheck  run the receipts atlas's independent verifier from a scratch copy
    python -m glweather heartbeat   optional: send hourly fixed-prompt probe transactions (<= 24 in total)
    python -m glweather now         refresh + analyze + dashboard
"""
import argparse
import json
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="glweather", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("refresh")
    r.add_argument("--address", action="append", help="contract or sender address to list (repeatable)")
    r.add_argument("--top", type=int, default=10, help="default: the N most-used atlas contracts")
    r.add_argument("--gap", type=float, default=2.5, help="seconds between requests (>= 1)")
    r.add_argument("--max-calls", type=int, default=40)
    sub.add_parser("status")
    a = sub.add_parser("analyze")
    a.add_argument("--quick", action="store_true", help="100 permutations instead of 500 (not the registered run)")
    sub.add_parser("dashboard")
    sub.add_parser("crosscheck")
    h = sub.add_parser("heartbeat")
    h.add_argument("--beats", type=int, default=1)
    h.add_argument("--every", type=int, default=3600)
    h.add_argument("--max-tx", type=int, default=24)
    n = sub.add_parser("now")
    n.add_argument("--top", type=int, default=10)
    args = ap.parse_args(argv)

    if args.cmd == "refresh":
        from . import live
        print(json.dumps(live.refresh(args.address, args.top, max(args.gap, 1.0), args.max_calls)))
    elif args.cmd == "status":
        from . import incidents
        for rec in incidents.fetch_direct():
            print(rec["provider"], "ok" if rec["ok"] else rec["error"])
    elif args.cmd == "analyze":
        from . import analyze
        k = 100 if args.quick else 500
        res = analyze.analyze(n_cal=k, n_far=k, n_secondary=min(200, k))
        print(json.dumps({c: res[c].get("pass", res[c].get("share_lt_25pct")) for c in ("C1", "C2", "C3")}))
    elif args.cmd == "dashboard":
        from . import dashboard
        print(dashboard.build())
    elif args.cmd == "crosscheck":
        from . import crosscheck
        res = crosscheck.run()
        print(json.dumps({k: res[k] for k in ("checks_total", "checks_pass", "relevant_all_pass")}))
    elif args.cmd == "heartbeat":
        from . import live
        d = live.heartbeat(args.beats, args.every, args.max_tx)
        print("contract", d.get("contract"), "transactions", d.get("transactions_sent"))
    elif args.cmd == "now":
        from . import analyze, dashboard, live
        print(json.dumps(live.refresh(None, args.top)))
        analyze.analyze()
        print(dashboard.build())
    return 0


if __name__ == "__main__":
    sys.exit(main())
