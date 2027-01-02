"""Datasources: one package per upstream source. They only download.

Adding a datasource
-------------------
1. Add a ``[[source]]`` entry to ``sources.toml`` (id, name, publisher, url,
   license, used_for, optional ttl_days).
2. Create ``datasources/<name>/`` with:
   - ``client.py``: URL builders and pure parsers (text -> models). No file I/O.
   - ``fetch.py``: ``fetch_<name>(settings, registry, session=None) -> Path``,
     which calls ``store.fetch`` into ``settings.raw_dir / "<name>"``.
   - ``models.py`` (optional): pydantic models for parsed records.
3. Add a node named ``<name>_raw`` in ``pipeline/raw.py``, above ``retrieved``,
   that calls the fetch function. ``retrieved`` depends on every ``*_raw`` node.
4. Test the parser on a tiny fixture and the fetch with a ``file:`` URL or a fake
   session (``tests/test_store.py`` shows both). Tests never touch the network.
"""
