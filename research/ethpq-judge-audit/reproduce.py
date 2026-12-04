#!/usr/bin/env python3
"""One command: regenerate every number in README.md from the pinned raw data, then verify.

  python3 reproduce.py            # offline: extract -> analyze -> manifest -> verify -> leak scan
  python3 reproduce.py --collect  # first re-fetch everything (read-only; ~10 min; results will differ
                                  # from the pinned snapshot as the ledgers move on)
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(*cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=HERE, check=True)


if "--collect" in sys.argv:
    run(sys.executable, "-m", "audit.collect", "sources", "http")
    run("node", "audit/rpc_read.mjs", "/tmp/ethpqaudit/rpc_snapshot.json")
    run(sys.executable, "-c", "import gzip,shutil;f=open('data/raw/rpc/snapshot.json.gz','wb');g=gzip.GzipFile(fileobj=f,mode='wb',mtime=0,filename='');shutil.copyfileobj(open('/tmp/ethpqaudit/rpc_snapshot.json','rb'),g);g.close();f.close()")
    run(sys.executable, "-m", "audit.materialize")
run(sys.executable, "-m", "audit.extract")
run(sys.executable, "-m", "audit.analyze")
run(sys.executable, "-m", "audit.manifest")
run(sys.executable, "verify.py")
run(sys.executable, "-m", "audit.leakscan")
