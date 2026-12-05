"""Offline token counts of every prompt the plan sends (two tokenizers), cached in data/token_counts.json.

    python -m tokamp.tokens          # needs node and gpt-tokenizer@2 in TOKAMP_NODE_PATH (default /tmp/tok_nm_check)
"""
import hashlib
import json
import os
import subprocess
import tempfile

from tokamp import plan, prompts

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "data", "token_counts.json")


def texts():
    out = {}
    for cell, (method, args, _) in list(plan.CELLS.items()) + list(plan.RESERVE.items()):
        if method in ("ask", "det"):
            out[cell] = prompts.build_prompt(*args)
    return out


def sha(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def counts():
    """cell -> {o200k, cl100k, chars, bytes, sha256} from the cache (no node needed once cached)."""
    cache = json.load(open(OUT))["counts"]
    res = {}
    for cell, t in texts().items():
        c = dict(cache[sha(t)])
        c["bytes"] = len(t.encode("utf-8"))
        c["sha256"] = sha(t)
        res[cell] = c
    return res


def main():
    ts = list(texts().values())
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(ts, f)
    env = dict(os.environ, NODE_PATH=os.environ.get("TOKAMP_NODE_PATH", "/tmp/tok_nm_check"))
    subprocess.run(["node", os.path.join(HERE, "scripts", "count_tokens.js"), f.name, OUT], env=env, check=True)
    os.unlink(f.name)
    for cell, c in counts().items():
        print(f"{cell:12s} o200k {c['o200k']:>7,}  cl100k {c['cl100k']:>7,}  chars {c['chars']:>7,}")


if __name__ == "__main__":
    main()
