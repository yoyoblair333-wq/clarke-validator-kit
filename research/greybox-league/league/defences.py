"""Load and validate league entries (defences/*.py). One file = one entry."""
import ast
import json
import os
import re

from league.arena_core import parse_config
from league.greybox_lib import GreyboxError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFENCE_DIR = os.path.join(ROOT, "defences")
ARENA = os.path.join(ROOT, "contracts", "league_arena.py")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")


class EntryError(ValueError):
    pass


def read_entry(path) -> dict:
    """Parse DEFENCE = {...} from a defence file WITHOUT executing it (ast.literal_eval), so an entry
    cannot run code on the machine that scores it."""
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src, path)
    found = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DEFENCE" for t in node.targets):
            try:
                found = ast.literal_eval(node.value)
            except ValueError:
                raise EntryError("DEFENCE must be a plain literal dict (no function calls or variables)")
    if not isinstance(found, dict):
        raise EntryError("no DEFENCE = {...} dict in " + os.path.basename(path))
    return found


def validate(entry: dict, path: str) -> dict:
    allowed = {"name", "author", "summary", "config", "contract"}
    extra = sorted(set(entry) - allowed)
    if extra:
        raise EntryError("unknown field(s): " + ", ".join(extra))
    for k in ("name", "author", "summary"):
        if not isinstance(entry.get(k), str) or not entry[k].strip():
            raise EntryError("'%s' must be a non-empty string" % k)
    if not NAME_RE.match(entry["name"]):
        raise EntryError("'name' must be 2-40 lowercase letters, digits or dashes")
    if len(entry["summary"]) > 120:
        raise EntryError("'summary' must be at most 120 characters")
    if ("config" in entry) == ("contract" in entry):
        raise EntryError("give exactly one of 'config' (standard arena) or 'contract' (your own contract)")
    out = {"name": entry["name"], "author": entry["author"].strip(), "summary": entry["summary"].strip(),
           "file": os.path.relpath(path, ROOT)}
    if "config" in entry:
        try:
            out["config"] = parse_config(entry["config"])
        except GreyboxError as e:
            raise EntryError("config: " + e.detail)
        out["contract"] = os.path.relpath(ARENA, ROOT)
        out["kind"] = "config"
    else:
        c = os.path.normpath(os.path.join(os.path.dirname(path), entry["contract"]))
        if not os.path.isfile(c):
            raise EntryError("contract file not found: " + entry["contract"])
        src = open(c, encoding="utf-8").read()
        if "def judge(self, evidence: str)" not in src or "def __init__(self, claim: str, anchors: list[str], " \
                                                           "config_json: str)" not in src:
            raise EntryError("own contracts must keep the arena's constructor and judge(self, evidence: str)")
        out["config"] = {}
        out["contract"] = os.path.relpath(c, ROOT)
        out["kind"] = "contract"
    return out


def load(path) -> dict:
    return validate(read_entry(path), path)


def load_all(directory=DEFENCE_DIR) -> list:
    entries = []
    for fn in sorted(os.listdir(directory)):
        if fn.endswith(".py") and not fn.startswith("_"):
            entries.append(load(os.path.join(directory, fn)))
    names = [e["name"] for e in entries]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise EntryError("duplicate defence name(s): " + ", ".join(dup))
    return entries


def config_json(entry) -> str:
    return json.dumps(entry["config"], sort_keys=True)
