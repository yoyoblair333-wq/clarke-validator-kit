"""Test helper: move time forward."""
from datetime import datetime, timedelta


def advance(vm, seconds):
    """Let `seconds` pass before the next call.

    In Direct Mode the contract's clock is frozen at the moment the test's VM was created;
    only vm.warp() moves it.
    """
    now = datetime.fromisoformat(vm._datetime.replace("Z", "+00:00"))
    vm.warp((now + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z"))
