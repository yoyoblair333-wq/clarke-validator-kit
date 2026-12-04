"""Run everything from saved files: python3 -m reveal.run [--quick]"""
from __future__ import annotations

import sys
import time

from . import collected, saved, studionet
from .inputs import HERE, write_json
from .model import reroll_probability


def main(argv=None):
    argv = argv or sys.argv[1:]
    quick = "--quick" in argv
    t0 = time.time()
    out = {"seed": 20261204, "quick": quick}
    out["bradbury_saved"] = saved.run()
    out["studionet_control"] = studionet.run()
    out["collected"] = collected.run(n_sim=300 if quick else 2000)
    out["reroll_example"] = {f"p={p}": [round(reroll_probability(p, k), 4) for k in range(4)] for p in (0.01, 0.05, 0.2)}
    out["runtime_seconds"] = round(time.time() - t0, 1)
    write_json(HERE / "data" / "summary.json", out)
    b = out["bradbury_saved"]
    pv = b["pivotality"]["bradbury"]
    print(f"Bradbury: last reveal can matter in {100 * pv['pivotal_share_lower']:.2f}%-{100 * pv['pivotal_share_upper']:.2f}% "
          f"of {pv['rounds']} five-seat rounds; unrevealed {b['unrevealed']['bradbury']['unrevealed']} of "
          f"{b['unrevealed']['bradbury']['commits']}")
    print("studionet:", {k: out["studionet_control"].get(k) for k in ("rounds_timed", "idle_seats", "idle_seat_was_slowest", "p")})
    print("collected:", out["collected"].get("status", out["collected"].get("rounds_complete")))
    return out


if __name__ == "__main__":
    main()
