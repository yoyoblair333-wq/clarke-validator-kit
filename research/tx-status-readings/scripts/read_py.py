"""Read transactions through one genlayer-py version's own client, against any endpoint
(studionet live, or the local replay server). Prints one JSON object.

    [PYTHONPATH=<genlayer-py checkout>] venv/bin/python scripts/read_py.py <endpoint> <get|get+wait> <hash> [...]

"get"      = client.get_transaction(hash)
"get+wait" = also client.wait_for_transaction_receipt(hash, retries=1, interval=0) (default target "decided")
"""
import json
import logging
import os
import sys

logging.disable(logging.CRITICAL)


def main():
    endpoint, mode, hashes = sys.argv[1], sys.argv[2], sys.argv[3:]
    import genlayer_py
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    out = {"sdk": "genlayer-py", "module": genlayer_py.__file__,
           "endpoint_kind": os.environ.get("READ_KIND") or ("replay" if "127.0.0.1" in endpoint else "live"), "reads": {}}
    try:
        client = create_client(chain=studionet, endpoint=endpoint)
    except Exception as e:
        out["client_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        print(json.dumps(out))
        return
    for h in hashes:
        r = {}
        try:
            tx = client.get_transaction(transaction_hash=h)
            r["get"] = {"ok": True, "status": tx.get("status"), "status_name": tx.get("status_name"),
                        "lifecycle": tx.get("lifecycle"), "result": tx.get("result"), "result_name": tx.get("result_name")}
        except Exception as e:
            r["get"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
        if mode == "get+wait":
            try:
                w = client.wait_for_transaction_receipt(transaction_hash=h, retries=1, interval=0)
                r["wait"] = {"ok": True, "returned": True, "lifecycle": w.get("lifecycle")}
            except Exception as e:
                msg = f"{type(e).__name__}: {str(e)[:200]}"
                r["wait"] = {"ok": "not found" not in msg.lower(), "returned": False, "error": msg}
        out["reads"][h] = r
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
