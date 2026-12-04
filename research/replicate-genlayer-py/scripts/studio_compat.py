"""pytest plugin: run genlayer-py's e2e suite against today's studionet without editing the repo.

Load with:  PYTHONPATH=/path/to/scripts uv run pytest tests/e2e -m studionet -p studio_compat
Environment switches (both on by default):
  COMPAT_FEES=1    when a deploy/write is sent with fees=None, pass client.estimate_transaction_fees()
  COMPAT_RUNNER=1  rewrite "py-genlayer:test" / "py-genlayer-multi:test" runner tags in deployed code to ":latest"
  COMPAT_RUNNER=pin  instead pin py-genlayer to the runner hash genlayer-project-boilerplate uses, and apply a
                   best-effort mechanical migration of the old contract API (MIGRATIONS below) to the current one
  COMPAT_WRITE_ESTIMATE=1  for writes, use client.estimate_transaction_fees_for_write() (Studio's per-call quote) instead
Each patch prints one line per call so the log shows what was changed.
"""
import os
import re

from genlayer_py.client.genlayer_client import GenLayerClient

FEES = os.environ.get("COMPAT_FEES", "1") == "1"
RUNNER = os.environ.get("COMPAT_RUNNER", "1") in ("1", "pin")
PIN_MODE = os.environ.get("COMPAT_RUNNER", "1") == "pin"
PIN = b"py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"
# Old (py-genlayer:test era) API -> current API as used by genlayer-project-boilerplate. Best effort, not exhaustive.
MIGRATIONS = [
    (b"import genlayer as gl\nfrom genlayer.types import *", b"from genlayer import *"),
    (b"gl.contract.Contract", b"gl.Contract"),
    (b"gl.storage.DynArray", b"DynArray"),
    (b"gl.storage.TreeMap", b"TreeMap"),
    (b"gl.storage.allow", b"allow_storage"),
    (b"gl.contract.get_at", b"gl.get_contract_at"),
    (b"gl.contract.deploy", b"gl.deploy_contract"),
]
_TAG = re.compile(rb'("Depends"\s*:\s*"py-genlayer(?:-multi)?):test"')

_orig_deploy = GenLayerClient.deploy_contract
_orig_write = GenLayerClient.write_contract


def _fix_code(code):
    if not RUNNER:
        return code
    raw = code.encode() if isinstance(code, str) else code
    if raw[:2] == b"PK":  # multi-file zip: left untouched (rewriting would break the archive)
        print("[studio_compat] zip contract left unchanged")
        return code
    if PIN_MODE:
        new = raw.replace(b"py-genlayer:test", PIN)
        for old, cur in MIGRATIONS:
            new = new.replace(old, cur)
        if new != raw:
            print("[studio_compat] runner pinned + API migrated")
        return new.decode() if isinstance(code, str) else new
    new = _TAG.sub(rb'\1:latest"', raw)
    if new != raw:
        print("[studio_compat] runner tag :test -> :latest")
    return new.decode() if isinstance(code, str) else new


def deploy_contract(self, code, *args, **kwargs):
    code = _fix_code(code)
    if FEES and kwargs.get("fees") is None:
        kwargs["fees"] = self.estimate_transaction_fees()
        print("[studio_compat] deploy fees injected, feeValue =", kwargs["fees"]["feeValue"])
    return _orig_deploy(self, code, *args, **kwargs)


def write_contract(self, *args, **kwargs):
    if FEES and kwargs.get("fees") is None and os.environ.get("COMPAT_WRITE_ESTIMATE") == "1":
        # Studio's per-call quote (sim_estimateTransactionFees), which sizes message allocations for emitted messages
        kwargs["fees"] = self.estimate_transaction_fees_for_write(
            address=kwargs["address"], function_name=kwargs["function_name"],
            account=kwargs.get("account"), args=kwargs.get("args"), kwargs=kwargs.get("kwargs"),
            value=kwargs.get("value", 0))
        print("[studio_compat] write fees from estimate_transaction_fees_for_write, feeValue =",
              kwargs["fees"]["feeValue"], "| messageAllocations =", len(kwargs["fees"].get("messageAllocations") or []))
    elif FEES and kwargs.get("fees") is None:
        kwargs["fees"] = self.estimate_transaction_fees()
        print("[studio_compat] write fees injected, feeValue =", kwargs["fees"]["feeValue"])
    return _orig_write(self, *args, **kwargs)


GenLayerClient.deploy_contract = deploy_contract
GenLayerClient.write_contract = write_contract


# Diagnostic: print the leader's result payload for every receipt that did not execute successfully,
# so the log shows the root cause even when pytest truncates the assertion message.
_orig_wait = GenLayerClient.wait_for_transaction_receipt


def wait_for_transaction_receipt(self, *args, **kwargs):
    r = _orig_wait(self, *args, **kwargs)
    try:
        lr = r["consensus_data"]["leader_receipt"]
        lr = lr[0] if isinstance(lr, list) else lr
        if lr.get("execution_result") != "SUCCESS":
            res = lr.get("result") or {}
            print("[studio_compat] leader", lr.get("execution_result"), "|", res.get("status"), "|",
                  str(res.get("payload"))[:200])
        else:
            print("[studio_compat] leader SUCCESS")
    except Exception as exc:  # receipt shape differs; just note it
        print("[studio_compat] receipt without leader_receipt:", type(exc).__name__)
    return r


GenLayerClient.wait_for_transaction_receipt = wait_for_transaction_receipt


# Optional: COMPAT_RETRIES=<n> raises the SDK's default polling budget (genlayer_py.config.transactions, default 10 x 3 s).
if os.environ.get("COMPAT_RETRIES"):
    from genlayer_py.config.transactions import transaction_config
    transaction_config.retries = int(os.environ["COMPAT_RETRIES"])
    print("[studio_compat] default receipt polling retries =", transaction_config.retries)
