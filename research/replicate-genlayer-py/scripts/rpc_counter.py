"""pytest plugin: count JSON-RPC requests per method the SDK sends, printed at session end.
Used to check whether the suite itself could approach studionet's 300 requests/minute limit."""
import collections, time
from genlayer_py.provider import provider as _p

COUNTS = collections.Counter()
T0 = time.time()
_cls = _p.GenLayerProvider
_orig = _cls.make_request


def make_request(self, method, *a, **k):
    COUNTS[method] += 1
    return _orig(self, method, *a, **k)


_cls.make_request = make_request


def pytest_sessionfinish(session, exitstatus):
    total = sum(COUNTS.values()); mins = (time.time() - T0) / 60
    print(f"\n[rpc_counter] {total} SDK RPC requests in {mins:.1f} min = {total / max(mins, 1e-9):.0f}/min")
    for m, n in COUNTS.most_common():
        print(f"[rpc_counter]   {m}: {n}")
