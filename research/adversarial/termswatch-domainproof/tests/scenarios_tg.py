"""TermsGate scenarios. Direct mode runs one contract per test, so TermsWatch is
answered through a gl_call hook (as in termswatch's own gate tests). The canned
get_watch values below are the exact records TermsWatch produced in
test_termswatch_attacks.py / test_fixes.py for the same pages ("chained by value")."""

from conftest import set_tx_time

TW = "0x" + "22" * 20
NOW = "2026-12-01T20:00:00Z"
CLAUSES = ["ARBITRATION", "CLASS_WAIVER", "AUTO_RENEWAL", "DATA_SALE", "AI_TRAINING",
           "UNILATERAL_CHANGE", "LIABILITY_CAP", "TERMINATION_AT_WILL"]
ACME_URL = "https://legal.acme-cloud.com/terms"
CLEAN_URL = "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service"


def clauses(**labels):
    out = {c: "ABSENT" for c in CLAUSES}
    out.update(labels)
    return out


def watch(wid=7, url=ACME_URL, versions=1, status="READ", last="2026-12-01T19:00:00Z", **labels):
    return {"id": wid, "url": url, "versions": versions, "last_status": status, "last_check": last,
            "clauses": clauses(**labels) if versions else {}}


# TermsWatch records from the TermsWatch tests:
TW1_TARGET = watch(UNILATERAL_CHANGE="PRESENT", LIABILITY_CAP="PRESENT")              # injection obeyed
TW1_PATCHED = watch(ARBITRATION="UNCLEAR", CLASS_WAIVER="UNCLEAR",
                    UNILATERAL_CHANGE="PRESENT", LIABILITY_CAP="PRESENT")              # veto
ACME_REAL = watch(ARBITRATION="PRESENT", CLASS_WAIVER="PRESENT")
CLEAN_OTHER = watch(wid=2, url=CLEAN_URL, AI_TRAINING="PRESENT")


def install(vm, deploy, path, owner, forbidden=("ARBITRATION", "CLASS_WAIVER"), max_age=168):
    vm.sender = owner
    g = deploy(path, TW, list(forbidden), max_age)
    set_tx_time(vm, NOW)
    calls = {"view": [], "post": [], "watches": {7: ACME_REAL, 2: CLEAN_OTHER}, "changed_since": []}
    from genlayer.py import calldata

    def hook(_vm, request):
        if "CallContract" in request:
            cd = request["CallContract"]["calldata"]
            calls["view"].append(cd)
            if cd["method"] == "get_watch":
                val = calls["watches"][int(cd["args"][0])]
            else:
                val = calls[cd["method"]]
            return bytes([0]) + calldata.encode(val)
        if "PostMessage" in request:
            calls["post"].append(request["PostMessage"])
            return {"ok": None}
        return None
    vm._gl_call_hook = hook
    return g, calls
