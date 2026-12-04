import json, pathlib, sys
import pytest

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "scripts"))


@pytest.fixture(scope="session")
def here():
    return HERE


@pytest.fixture(scope="session")
def spec():
    return json.loads((HERE / "data/citations.json").read_text())


@pytest.fixture(scope="session")
def manifest():
    return json.loads((HERE / "MANIFEST.json").read_text())
