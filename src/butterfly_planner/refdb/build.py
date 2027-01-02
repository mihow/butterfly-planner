"""Load the reference tables and build the SQLite database."""

from __future__ import annotations

import json
import sqlite3
import tomllib
from dataclasses import dataclass
from importlib import resources
from typing import TYPE_CHECKING, Any

from butterfly_planner.refdb.models import ButterflyCount, Event, Place, Row, Source

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from pathlib import Path

_PACKAGE = resources.files("butterfly_planner.refdb")


@dataclass(frozen=True)
class ReferenceTables:
    """All rows kept as text files in ``refdb/tables/``."""

    sources: list[Source]
    places: list[Place]
    events: list[Event]
    counts: list[ButterflyCount]


def _read[T: Row](filename: str, key: str, model: type[T]) -> list[T]:
    text = (_PACKAGE / "tables" / filename).read_text(encoding="utf-8")
    return [model.model_validate(row) for row in tomllib.loads(text)[key]]


def _check_unique(label: str, ids: Iterable[str]) -> None:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            raise ValueError(f"duplicate {label} id: {item}")
        seen.add(item)


def load_tables() -> ReferenceTables:
    """Read and validate every table file."""
    tables = ReferenceTables(
        sources=_read("sources.toml", "source", Source),
        places=_read("places.toml", "place", Place),
        events=_read("events.toml", "event", Event),
        counts=_read("counts.toml", "count", ButterflyCount),
    )
    _check_unique("source", (s.id for s in tables.sources))
    _check_unique("place", (p.id for p in tables.places))
    _check_unique("event", (e.id for e in tables.events))
    return tables


def _insert(db: sqlite3.Connection, table: str, rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        return
    columns = list(rows[0])
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})"
    )
    db.executemany(sql, rows)


def _as_row(row: Row) -> dict[str, Any]:
    return {
        key: json.dumps(value) if isinstance(value, list) else value
        for key, value in row.model_dump(mode="json").items()
    }


def build_database(
    path: Path,
    tables: ReferenceTables | None = None,
    specimens: Sequence[Mapping[str, Any]] = (),
) -> dict[str, int]:
    """Write the SQLite file at ``path`` and return the row count per table.

    The file is rebuilt from scratch and swapped in only once it is complete, so
    a failed build leaves the previous database in place.
    """
    tables = tables or load_tables()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.unlink(missing_ok=True)

    db = sqlite3.connect(partial)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript((_PACKAGE / "schema.sql").read_text(encoding="utf-8"))
        with db:
            _insert(db, "sources", [_as_row(r) for r in tables.sources])
            _insert(db, "places", [_as_row(r) for r in tables.places])
            _insert(db, "events", [_as_row(r) for r in tables.events])
            _insert(db, "butterfly_counts", [_as_row(r) for r in tables.counts])
            _insert(db, "specimens", specimens)
        totals = {
            name: db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            for name in ("sources", "places", "events", "butterfly_counts", "specimens")
        }
    except BaseException:
        db.close()
        partial.unlink(missing_ok=True)
        raise
    db.close()
    partial.replace(path)
    return totals
