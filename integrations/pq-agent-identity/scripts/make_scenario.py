#!/usr/bin/env python3
"""Write data/scenario.json: the steps and their hand labels (frozen before the live run), the
policies, and the delegation bodies. --check fails if the file differs from pqagent/scenario.py."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqagent import scenario as S  # noqa: E402

OUT = os.path.join(ROOT, "data", "scenario.json")


def doc():
    return {"schema": "pq-agent-identity.scenario/1", "agent_registry": S.AGENT_REGISTRY,
            "agents": [{"agentId": n, "name": nm} for n, nm in S.AGENTS], "policies": {str(k): v for k, v in S.POLICY.items()},
            "fake_policy_4": S.FAKE_POLICY_4,
            "delegations": {"a01": S.D_PRE, "g05": S.D_BACKDATED, "g06": S.D_POST_OK, "g07": S.D_POST_BAD, "g08": S.D_INJECTED},
            "steps": S.steps()}


if __name__ == "__main__":
    text = json.dumps(doc(), indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        ok = os.path.exists(OUT) and open(OUT).read() == text
        print("scenario:", "current" if ok else "OUT OF DATE")
        sys.exit(0 if ok else 1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write(text)
    print("wrote data/scenario.json,", len(doc()["steps"]), "steps")
