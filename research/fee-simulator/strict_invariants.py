"""pytest plugin: make check_all_invariants fail loudly when it reports violations.
The function returns (ok, violations) and never raises, so callers that ignore the
return value can't fail on an invariant violation. This wrapper raises instead."""
import collections, json, os
import src.fee_simulator.specification.invariants.checker as C
_orig = C.check_all_invariants
STATS = collections.Counter()
def strict(*a, **k):
    ok, v = _orig(*a, **k)
    STATS['calls'] += 1
    if not ok:
        STATS['violating_calls'] += 1
        for x in v: STATS['kind:' + x.split(':')[0]] += 1
        raise AssertionError("invariant violations: " + " | ".join(v[:5]))
    return ok, v
C.check_all_invariants = strict
def pytest_sessionfinish(session, exitstatus):
    p = os.environ.get('STRICT_STATS')
    if p:
        with open(p + '.' + str(os.getpid()), 'w') as f: json.dump(dict(STATS), f)
