"""Tests for the reference database and the OSAC specimen parser."""

from __future__ import annotations

import io
import sqlite3
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from butterfly_planner.cli import main
from butterfly_planner.config import get_settings
from butterfly_planner.datasources import osac
from butterfly_planner.refdb import build_database, load_tables, render_sources
from butterfly_planner.refdb.build import _check_unique
from butterfly_planner.refdb.models import Event, Place

COLUMNS = (
    "catalogNumber,Family,Genus,specificEpithet,InfraspecificEpithet,scientificName,"
    "state/province,county,locality,decimalLatitude,decimalLongitude,"
    "minimumElevationInMeters,year,month,day"
)
ROWS = (
    "A1,Papilionidae,Parnassius,clodius,claudianus,garbledgarbled,Oregon,Jefferson,"
    "Camp Sherman,44.46,-121.64,914,1973,7,4",
    "A2,Pieridae,Colias,eurytheme,,Colias eurytheme,Washington,,Ménétriés Creek,,,,19--,7,8-Jul",
    "A3,Pieridae,Colias,eurytheme,,Colias eurytheme,Nevada,,,,,,1950,5,1",
)


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("OSAC 4.21.33 PM", "\r\n".join((COLUMNS, *ROWS)).encode("latin-1"))
        z.writestr("__MACOSX/._OSAC 4.21.33 PM", b"junk")
    path = tmp_path / "osac.zip"
    path.write_bytes(buffer.getvalue())
    return path


def test_build_writes_every_row(tmp_path: Path) -> None:
    tables = load_tables()
    path = tmp_path / "derived" / "reference.sqlite"
    totals = build_database(path, tables)
    assert totals == {
        "sources": len(tables.sources),
        "places": len(tables.places),
        "events": len(tables.events),
        "butterfly_counts": len(tables.counts),
        "specimens": 0,
    }
    with sqlite3.connect(path) as db:
        species = db.execute(
            "SELECT species FROM butterfly_counts "
            "WHERE place_id = 'metolius' AND count_date = '2026-07-11'"
        ).fetchone()
    assert species == (45,)


def test_unknown_source_fails_and_keeps_old_database(tmp_path: Path) -> None:
    tables = load_tables()
    path = tmp_path / "reference.sqlite"
    build_database(path, tables)
    before = path.read_bytes()
    bad = tables.places[0].model_copy(update={"source_id": "missing"})
    with pytest.raises(sqlite3.IntegrityError):
        build_database(path, replace(tables, places=[bad]))
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_seeded_status_matches_the_rows() -> None:
    """A source is marked seeded exactly when some row cites it."""
    tables = load_tables()
    cited = {row.source_id for row in (*tables.places, *tables.events, *tables.counts)}
    assert {s.id for s in tables.sources if s.status == "seeded"} == cited | {osac.SOURCE_ID}


def test_duplicate_ids_are_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate source id: a"):
        _check_unique("source", ["a", "b", "a"])


def test_place_needs_both_coordinates() -> None:
    with pytest.raises(ValidationError, match="both lat and lon"):
        Place(id="x", name="X", state="OR", lat=44.0, source_id="s")


def test_event_cannot_end_before_it_starts() -> None:
    with pytest.raises(ValidationError, match="end_date"):
        Event.model_validate(
            {
                "id": "x",
                "name": "X",
                "kind": "walk",
                "start_date": "2027-05-02",
                "end_date": "2027-05-01",
                "status": "announced",
                "url": "https://example.com",
                "source_id": "s",
            }
        )


def test_committed_sources_page_is_current() -> None:
    """Fails when sources.toml changed without `butterfly-planner refdb docs`."""
    page = Path(__file__).parent.parent / "docs" / "sources.md"
    sources = load_tables().sources
    rendered = render_sources(sources)
    assert page.read_text(encoding="utf-8") == rendered
    assert all(f"`{s.id}`" in rendered for s in sources)


def test_parse_archive_keeps_oregon_and_washington(archive: Path, tmp_path: Path) -> None:
    rows = osac.parse_archive(archive)
    assert [r["catalog_number"] for r in rows] == ["A1", "A2"]
    oregon, washington = rows
    assert oregon["scientific_name"] == "Parnassius clodius claudianus"
    assert (oregon["lat"], oregon["month"], oregon["day"]) == (44.46, 7, 4)
    assert washington["locality"] == "Ménétriés Creek"
    assert (washington["lat"], washington["year"], washington["day"]) == (None, None, None)

    path = tmp_path / "reference.sqlite"
    assert build_database(path, specimens=rows)["specimens"] == 2
    with sqlite3.connect(path) as db:
        months = db.execute("SELECT * FROM specimen_months ORDER BY state").fetchall()
    assert months == [("Parnassius clodius", "OR", 7, 1), ("Colias eurytheme", "WA", 7, 1)]


def test_parse_archive_rejects_unexpected_contents(tmp_path: Path) -> None:
    path = tmp_path / "empty.zip"
    with zipfile.ZipFile(path, "w"):
        pass
    with pytest.raises(ValueError, match="expected one data file"):
        osac.parse_archive(path)


def test_fetch_archive_downloads_once(tmp_path: Path) -> None:
    path = tmp_path / "reference" / "osac.zip"
    response = MagicMock(content=b"PK\x03\x04data")
    with patch("butterfly_planner.datasources.osac.specimens.session.get") as get:
        get.return_value = response
        osac.fetch_archive(path)
        osac.fetch_archive(path)
    get.assert_called_once()
    assert path.read_bytes() == b"PK\x03\x04data"


def test_fetch_archive_rejects_an_error_page(tmp_path: Path) -> None:
    path = tmp_path / "osac.zip"
    with patch("butterfly_planner.datasources.osac.specimens.session.get") as get:
        get.return_value = MagicMock(content=b"<html>")
        with pytest.raises(ValueError, match="did not return a zip"):
            osac.fetch_archive(path)
    assert not path.exists()


def test_cli_builds_database_and_docs(
    tmp_path: Path, archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    page = tmp_path / "sources.md"
    try:
        with patch("butterfly_planner.datasources.osac.fetch_archive", return_value=archive):
            monkeypatch.setattr(
                "sys.argv", ["butterfly-planner", "refdb", "build", "--with-specimens"]
            )
            assert main() == 0
        monkeypatch.setattr(
            "sys.argv", ["butterfly-planner", "refdb", "docs", "--output", str(page)]
        )
        assert main() == 0
    finally:
        get_settings.cache_clear()
    assert (tmp_path / "data" / "derived" / "reference.sqlite").exists()
    assert page.read_text(encoding="utf-8").startswith("# References and sources")
