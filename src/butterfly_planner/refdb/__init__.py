"""Reference database: sources, places, events, butterfly counts and specimens.

The rows live as reviewable text in ``refdb/tables/*.toml`` and are built into a
SQLite file by ``butterfly-planner refdb build``. See docs/reference-database.md.

Adding rows
-----------
1. Add the source to ``tables/sources.toml`` if it is not there.
2. Add rows to the matching table file, with that ``source_id``.
3. Run ``butterfly-planner refdb docs`` and ``butterfly-planner refdb build``.

Adding a table
--------------
1. Add the table to ``schema.sql`` with a ``source_id`` column.
2. Add a row model to ``models.py`` and a file to ``tables/``.
3. Load and insert it in ``build.py``.
"""

from butterfly_planner.refdb.build import ReferenceTables, build_database, load_tables
from butterfly_planner.refdb.docs import render_sources

__all__ = ["ReferenceTables", "build_database", "load_tables", "render_sources"]
