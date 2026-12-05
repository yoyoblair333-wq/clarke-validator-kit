"""Offline, exhaustive decoder check for one genlayer-py version (PREREG.md O3-O6). No network.

    # 0.19.2 (installed wheel):
    venv/bin/python -I scripts/offline_py.py py0.19.2 data/offline/py0.19.2.json
    # 0.20-dev from a checkout:
    PYTHONPATH=<genlayer-py checkout> venv/bin/python scripts/offline_py.py py0.20 data/offline/py0.20.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def attempt(f):
    try:
        v = f()
        if hasattr(v, "value") and not isinstance(v, dict):
            v = v.value
        return {"ok": True, "value": v}
    except Exception as e:  # recorded, never hidden
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:150]}"}


def main():
    label, out = sys.argv[1], sys.argv[2]
    import genlayer_py
    from genlayer_py.types import transactions as T
    try:
        from importlib.metadata import version
        ver = version("genlayer-py")
    except Exception:
        ver = None
    cw = json.load(open(os.path.join(HERE, "data/crosswalk.json")))
    status_names = sorted({e["name"] for a in cw["artifacts"] if a["scope"] == "status" for e in a["entries"]})
    result_names = sorted({e["name"] for a in cw["artifacts"] if a["scope"] == "result" for e in a["entries"]})
    n2n = T.PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME
    life = T.transaction_lifecycle_from_protocol_status
    outc = T.transaction_outcome_from_protocol_result
    res = {"sdk": "genlayer-py", "label": label, "module_file": os.path.relpath(genlayer_py.__file__, "/"),
           "dist_version_installed": ver, "python": sys.version.split()[0], "ordinals": {}, "names": {}, "results": {}}
    for o in range(21):
        s = str(o)
        res["ordinals"][s] = {
            "numberToName": n2n[s].value if s in n2n else None,
            "lifecycle_int": attempt(lambda o=o: life(o)),
            "lifecycle_str": attempt(lambda s=s: life(s)),
        }
    for n in status_names:
        res["names"][n] = {
            "lifecycle": attempt(lambda n=n: life(n)),
            # the Studio path first maps ACTIVATED to PENDING, then calls the same function
            "studio_path_lifecycle": attempt(lambda n=n: life(T.ProtocolTransactionStatus.PENDING if n == "ACTIVATED" else n)),
        }
    for x in list(range(8)) + result_names:
        res["results"][str(x)] = attempt(lambda x=x: outc(x))
    with open(out, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"{label}: 21 ordinals, {len(status_names)} names, {len(res['results'])} results -> {out}")


if __name__ == "__main__":
    main()
