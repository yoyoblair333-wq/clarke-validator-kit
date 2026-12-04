"""The retirement registry: data/models.csv, one row per model, every date tied to a source file."""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
MODELS_CSV = os.path.join(DATA, "models.csv")

# Lifecycle values used in models.csv
HAS_SHUTDOWN = {"deprecated", "retired_redirect", "retired"}
LIFECYCLES = {
    "deprecated", "retired_redirect", "retired", "active_window", "active_no_date",
    "preview_no_date", "no_schedule", "unchecked", "not_listed", "floating_alias", "local",
}


def parse_date(s: str) -> dt.date | None:
    s = (s or "").strip()
    return dt.date.fromisoformat(s) if s else None


def norm(model_id: str) -> str:
    """Normalise a model id as written in a config to a lookup key.

    Drops a `policy:prd-` router prefix, a `backend:` chain prefix and a `vendor/` path prefix,
    lower-cases, and treats '.' and '-' the same (claude-haiku-4.5 == claude-haiku-4-5).
    """
    s = model_id.strip().lower()
    s = re.sub(r"^policy:prd-", "", s)
    if "/" in s:
        s = s.rsplit("/", 1)[1]
    s = s.replace(".", "-")
    return s


@dataclass
class Model:
    key: str
    provider: str
    aliases: list[str]
    lifecycle: str
    announced: dt.date | None
    shutdown: dt.date | None
    earliest: dt.date | None
    on_retirement: str
    replacement: str
    source_id: str
    source_url: str
    note: str
    extra: dict = field(default_factory=dict)

    @property
    def replacement_stated(self) -> bool:
        return bool(self.replacement) and self.lifecycle != "active_window"


def load(path: str = MODELS_CSV) -> list[Model]:
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["lifecycle"] not in LIFECYCLES:
                raise ValueError(f"{r['model_key']}: unknown lifecycle {r['lifecycle']!r}")
            m = Model(
                key=r["model_key"], provider=r["provider"],
                aliases=[a for a in r["aliases"].split(";") if a],
                lifecycle=r["lifecycle"], announced=parse_date(r["announced"]),
                shutdown=parse_date(r["shutdown"]), earliest=parse_date(r["earliest_retirement"]),
                on_retirement=r["on_retirement"], replacement=r["replacement"],
                source_id=r["source_id"], source_url=r["source_url"], note=r["note"],
            )
            if m.lifecycle in HAS_SHUTDOWN and not m.shutdown:
                raise ValueError(f"{m.key}: lifecycle {m.lifecycle} needs a shutdown date")
            if (m.shutdown or m.earliest or m.announced) and not (m.source_id and m.source_url):
                raise ValueError(f"{m.key}: a date without a source")
            out.append(m)
    return out


class Registry:
    def __init__(self, models: list[Model] | None = None):
        self.models = models if models is not None else load()
        self.by_key = {m.key: m for m in self.models}
        self._index: dict[str, Model] = {}
        for m in self.models:
            for a in [m.key, *m.aliases]:
                k = norm(a)
                other = self._index.get(k)
                if other is not None and other.key != m.key:
                    raise ValueError(f"alias {a!r} maps to both {other.key} and {m.key}")
                self._index[k] = m

    def lookup(self, model_id: str) -> Model | None:
        m = self._index.get(norm(model_id))
        if m is None:
            # dated snapshot of a known alias, e.g. claude-haiku-4-5-20251001 or gpt-4o-2024-11-20
            stripped = re.sub(r"-(\d{8}|\d{4}-\d{2}-\d{2}|\d{4})$", "", norm(model_id))
            m = self._index.get(stripped)
        return m
