"""glnetdiff command line.

  python3 -m glnetdiff snapshot --sources DIR [-o snapshot.json]
  python3 -m glnetdiff run (--sources DIR | --snapshot FILE) [--a bradbury-phase-3] [--b clarke] [--out DIR]
  python3 -m glnetdiff dirs NETWORKS_DIR_A NETWORKS_DIR_B --a NAME --b NAME [--out DIR]
  python3 -m glnetdiff live --rpc URL [--deployment clarke] (--sources DIR | --snapshot FILE)   # untested here

Exit status: 0 = no DRIFT finding, 1 = at least one DRIFT finding, 2 = usage or input error.
"""
import argparse
import json
import os
import sys
import time

from .core import analyze, build_snapshot
from .report import markdown
from .sources import Source, load_lock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _snap(args):
    if getattr(args, "snapshot", None):
        return json.load(open(args.snapshot))
    srcs = load_lock(os.path.join(HERE, "sources.lock.json"), args.sources)
    srcs = {k: v for k, v in srcs.items() if os.path.isdir(v.root)}
    if "genlayer-networks" not in srcs:
        sys.exit("genlayer-networks not found under %s (run fetch_sources.sh)" % args.sources)
    deps = tuple(args.deployments.split(",")) if getattr(args, "deployments", None) else ("bradbury-phase-3", "clarke")
    return build_snapshot(srcs, deps)


def _write(out, res, snap):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "report.json"), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(os.path.join(out, "CHANGELOG.md"), "w") as f:
        f.write(markdown(res, snap))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="glnetdiff")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--sources", required=True)
    s.add_argument("--deployments")
    s.add_argument("-o", "--output", default="-")
    r = sub.add_parser("run")
    r.add_argument("--sources")
    r.add_argument("--snapshot")
    r.add_argument("--deployments")
    r.add_argument("--a", default="bradbury-phase-3")
    r.add_argument("--b", default="clarke")
    r.add_argument("--out")
    r.add_argument("--quiet", action="store_true")
    d = sub.add_parser("dirs", help="diff two genlayer-networks checkouts (book + ABIs only)")
    d.add_argument("dir_a")
    d.add_argument("dir_b")
    d.add_argument("--a", required=True)
    d.add_argument("--b", required=True)
    d.add_argument("--out")
    d.add_argument("--fail-on", default="", help="comma-separated change categories that make the exit status 1, e.g. book.key_removed,book.key_repointed,entry.removed,entry.signature_changed")
    lv = sub.add_parser("live", help="UNTESTED HERE: compare a book with a chain RPC")
    lv.add_argument("--rpc", required=True)
    lv.add_argument("--deployment", default="clarke")
    lv.add_argument("--sources")
    lv.add_argument("--snapshot")
    lv.add_argument("--header", action="append", default=[], help="extra HTTP header 'Name: value' (for example an RPC key header); never printed")
    args = ap.parse_args(argv)

    t0 = time.time()
    if args.cmd == "snapshot":
        snap = _snap(args)
        txt = json.dumps(snap, indent=None, sort_keys=True, separators=(",", ":"))
        if args.output == "-":
            print(txt)
        else:
            with open(args.output, "w") as f:
                f.write(txt + "\n")
        return 0
    if args.cmd == "run":
        if not (args.sources or args.snapshot):
            ap.error("run needs --sources or --snapshot")
        snap = _snap(args)
        res = analyze(snap, args.a, args.b)
        res["runtime_s"] = round(time.time() - t0, 3)
        if args.out:
            _write(args.out, res, snap)
        if not args.quiet:
            print(json.dumps({"summary": res["summary"], "findings": res["finding_summary"], "drift": res["drift"], "runtime_s": res["runtime_s"]}, indent=1))
        return 1 if res["drift"] else 0
    if args.cmd == "dirs":
        from .book import load_deployment
        from .diff import diff_deployments, summarize
        A = load_deployment(Source("a", args.dir_a, "worktree"), args.a)
        B = load_deployment(Source("b", args.dir_b, "worktree"), args.b)
        items = diff_deployments(A, B)
        res = {"pair": [args.a, args.b], "summary": summarize(items), "changes": items, "findings": [], "finding_summary": {}, "drift": 0}
        if args.out:
            _write(args.out, res, {"sources": {"a": "worktree", "b": "worktree"}})
        print(json.dumps(res["summary"], indent=1))
        fail = {c.strip() for c in args.fail_on.split(",") if c.strip()}
        hits = [c for c in items if c["category"] in fail]
        if hits:
            print("%d change(s) in --fail-on categories" % len(hits), file=sys.stderr)
            return 1
        return 0
    if args.cmd == "live":
        from .live import live_check
        snap = _snap(args)
        dep = snap["deployments"][args.deployment]
        headers = dict(h.split(":", 1) for h in args.header)
        headers = {k.strip(): v.strip() for k, v in headers.items()}
        try:
            rows = live_check(args.rpc, dep, snap["docs"]["manifests"].get(args.deployment), headers)
        except OSError as e:
            print("live mode could not reach the RPC: %s" % e, file=sys.stderr)
            return 2
        bad = [x for x in rows if not x.get("ok")]
        print(json.dumps({"checked": len(rows), "failed": bad}, indent=1))
        return 1 if bad else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
