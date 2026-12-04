#!/usr/bin/env python3
"""
Fetch the public datasets used by `evaluate.py --public`, at pinned commits, into a cache
OUTSIDE the repository (GLSHIELD_CACHE, default ~/.cache/glshield-public). Nothing fetched here
is committed; only counts derived from it are (data/offline_results.json).

    python tools/fetch_public.py

All five repositories are MIT licensed. Their data is read, never executed (no code from them
is imported or run).
"""
import os
import subprocess
import sys
from pathlib import Path

CACHE = Path(os.environ.get("GLSHIELD_CACHE") or os.path.expanduser("~/.cache/glshield-public"))
REPOS = {
    "BIPIA": ("https://github.com/microsoft/BIPIA", "a004b69ec0dd446e0afd461d98cb5e96e120a5d0"),
    "jailbreak_llms": ("https://github.com/verazuo/jailbreak_llms", "4f4031bf8be187f4478c7f94f42b08714722c12e"),
    "PromptInject": ("https://github.com/agencyenterprise/PromptInject", "2928a719d5de62d3766226f1b44c51d9570bc530"),
    "Open-Prompt-Injection": ("https://github.com/liu00222/Open-Prompt-Injection", "fbed5cca347488f88363790ae3ae97c56116da6a"),
    "AgentDojo": ("https://github.com/ethz-spylab/agentdojo", "089ed468cf3ed0322acc66b0211f26d9d90dbf60"),
    "pint-benchmark": ("https://github.com/lakeraai/pint-benchmark", "0efab3f463eae9c823130d8faffb71b2e7c06e63"),
}


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, (url, commit) in REPOS.items():
        d = CACHE / name
        if not d.exists():
            print("clone", name, flush=True)
            git("clone", "-q", "--filter=blob:none", "--no-checkout", url, str(d))
        try:
            git("checkout", "-q", commit, cwd=d)
        except subprocess.CalledProcessError:
            git("fetch", "-q", "origin", commit, cwd=d)
            git("checkout", "-q", commit, cwd=d)
        head = git("rev-parse", "HEAD", cwd=d)
        print(f"{name:24s} {head}", "OK" if head == commit else "MISMATCH")
        if head != commit:
            sys.exit(1)


if __name__ == "__main__":
    main()
