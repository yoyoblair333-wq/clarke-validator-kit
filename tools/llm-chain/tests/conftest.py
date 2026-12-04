import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from fakeprovider import FakeProvider  # noqa: E402


@pytest.fixture
def providers():
    made = []

    def make(**kw):
        p = FakeProvider(**kw)
        made.append(p)
        return p

    yield make
    for p in made:
        p.close()
