import datetime as dt

import pytest

from sunsetkit import checker
from sunsetkit.configs import Entry
from sunsetkit.registry import Model, Registry

T = dt.date(2026, 12, 4)


def mk(**kw):
    base = dict(key="m", provider="P", aliases=["m"], lifecycle="deprecated", announced=None, shutdown=None,
                earliest=None, on_retirement="reject", replacement="r", source_id="S01", source_url="https://x", note="")
    base.update(kw)
    return Model(**base)


@pytest.mark.parametrize("d,n,exp", [
    (dt.date(2026, 1, 31), 1, dt.date(2026, 2, 28)),
    (dt.date(2027, 8, 31), 6, dt.date(2028, 2, 29)),
    (dt.date(2026, 12, 4), 18, dt.date(2028, 6, 4)),
    (dt.date(2026, 12, 4), 12, dt.date(2027, 12, 4)),
])
def test_add_months(d, n, exp):
    assert checker.add_months(d, n) == exp


def test_shutdown_boundaries():
    assert checker.classify(mk(shutdown=T), T, 30).code == "RETIRED"
    assert checker.classify(mk(shutdown=T - dt.timedelta(days=1)), T, 30).code == "RETIRED"
    assert checker.classify(mk(shutdown=T + dt.timedelta(days=30)), T, 30).code == "RETIRING"
    v = checker.classify(mk(shutdown=T + dt.timedelta(days=31)), T, 30)
    assert v.code == "DEPRECATED" and v.severity == "WARN" and v.days == 31


def test_redirect_is_its_own_failure():
    v = checker.classify(mk(lifecycle="retired_redirect", shutdown=dt.date(2026, 5, 15), on_retirement="redirect"), T, 30)
    assert v.code == "RETIRED_REDIRECTED" and v.severity == "FAIL" and v.days == -203


def test_window_states():
    assert checker.classify(mk(lifecycle="active_window", earliest=dt.date(2026, 10, 15)), T, 30).code == "WINDOW_OPEN"
    assert checker.classify(mk(lifecycle="active_window", earliest=T + dt.timedelta(days=10)), T, 30).code == "WINDOW_SOON"
    assert checker.classify(mk(lifecycle="active_window", earliest=T + dt.timedelta(days=31)), T, 30).code == "OK"


def test_other_states():
    assert checker.classify(None, T, 30).code == "UNKNOWN"
    assert checker.classify(mk(lifecycle="floating_alias"), T, 30).code == "FLOATING"
    assert checker.classify(mk(lifecycle="preview_no_date"), T, 30).code == "PREVIEW"
    assert checker.classify(mk(lifecycle="no_schedule"), T, 30).severity == "INFO"
    assert checker.classify(mk(lifecycle="local"), T, 30).code == "OK"


def test_replacement_suggestion_is_labelled_when_not_stated():
    assert checker.suggestion(mk(lifecycle="active_window", replacement="x")).endswith("not a stated replacement)")
    assert checker.suggestion(mk(replacement="x")) == "x"


def test_disabled_entries_downgraded_and_exit_codes():
    reg = Registry()
    rows = checker.check_entries([Entry("gpt-4o", "openai", False)], reg, T, 180)
    assert rows[0]["code"] == "RETIRING" and rows[0]["severity"] == "INFO"
    assert checker.exit_code(rows) == 0
    rows = checker.check_entries([Entry("gpt-4o", "openai", True)], reg, T, 180)
    assert checker.exit_code(rows) == 2
    rows = checker.check_entries([Entry("nobody-knows-this-1")], reg, T, 180)
    assert checker.exit_code(rows) == 1


def test_real_registry_dates():
    reg = Registry()
    assert checker.classify(reg.lookup("mistral-large-2512"), T, 147).code == "RETIRING"
    assert checker.classify(reg.lookup("mistral-large-2512"), T, 146).code == "DEPRECATED"
    assert checker.classify(reg.lookup("gpt-5"), T, 7).code == "RETIRING"
    assert checker.classify(reg.lookup("gpt-5"), dt.date(2026, 12, 11), 7).code == "RETIRED"
