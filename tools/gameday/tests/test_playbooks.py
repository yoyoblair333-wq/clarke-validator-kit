import glob
import io
import os
import re

import pytest

from conftest import gd

SECTIONS = ["## Severity", "## Detection signals", "## First 5 minutes", "## Mitigation", "## Rollback",
            "## Comms template", "## Drill", "## Related"]
LINK = re.compile(r"\]\(([^)]+)\)")


def md_files():
    return sorted(glob.glob(os.path.join(gd.HERE, "**", "*.md"), recursive=True))


@pytest.mark.parametrize("name", gd.playbook_names())
def test_playbook_structure(name):
    m = gd.playbook_meta(name)
    t = m["text"]
    assert m["severity"] in ("SEV1", "SEV2", "SEV3")
    pos = [t.find(s) for s in SECTIONS]
    assert all(p >= 0 for p in pos), [s for s, p in zip(SECTIONS, pos) if p < 0]
    assert pos == sorted(pos), "sections out of order"
    comms = t[t.find("## Comms template"):t.find("## Drill")]
    assert "```" in comms and "Next update" in comms or "[SEV1]" in comms
    first5 = t[t.find("## First 5 minutes"):t.find("## Mitigation")]
    assert len(re.findall(r"^\d+\. ", first5, re.M)) >= 3


@pytest.mark.parametrize("path", md_files(), ids=lambda p: os.path.relpath(p, gd.HERE))
def test_relative_links_resolve(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        p = os.path.normpath(os.path.join(os.path.dirname(path), target.split("#")[0]))
        assert os.path.exists(p), "%s -> %s" % (os.path.relpath(path, gd.HERE), target)


@pytest.mark.parametrize("path", md_files(), ids=lambda p: os.path.relpath(p, gd.HERE))
def test_no_dollar_values(path):
    with open(path, encoding="utf-8") as fh:
        assert not re.search(r"\$\s?\d", fh.read())


def test_every_playbook_drill_exists():
    drills = gd.load_drills()
    for name in gd.playbook_names():
        t = gd.playbook_meta(name)["text"]
        sect = t[t.find("## Drill"):]
        named = re.findall(r"`((?:tt|tech)-[a-z0-9-]+)`", sect)
        assert named, name
        for d in named:
            assert d in drills, (name, d)


def test_playbook_commands():
    out = io.StringIO()
    assert gd.main(["playbooks"], out=out) == 0
    assert all(n in out.getvalue() for n in gd.playbook_names())
    out = io.StringIO()
    assert gd.main(["playbook", "key-compromise"], out=out) == 0
    assert "glv-rotate" in out.getvalue()
    out = io.StringIO()
    assert gd.main(["playbook", "nope"], out=out) == 2
