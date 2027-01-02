"""Download and parse the OSAC Lepidoptera dataset (Shepard et al. 2018).

Dated museum specimens of skippers, whites and swallowtails, 1800s to 2017.

Licence: the article page says CC BY 4.0, but every row of the data file says
CC BY-NC-SA 3.0. Treat the stricter one as binding: keep the records in the local
``data/`` directory and do not commit them.
"""

from __future__ import annotations

import csv
import io
import zipfile
from typing import TYPE_CHECKING, Any

from butterfly_planner.services.http import session

if TYPE_CHECKING:
    from pathlib import Path

ARCHIVE_URL = "https://journals3.library.oregonstate.edu/CatalogOSAC/article/download/5511/7231"
SOURCE_ID = "osac_lepidoptera"
STATES = {"Oregon": "OR", "Washington": "WA"}


def fetch_archive(path: Path) -> Path:
    """Download the dataset zip to ``path`` unless it is already there."""
    if path.exists():
        return path
    response = session.get(ARCHIVE_URL, timeout=120)
    response.raise_for_status()
    if not response.content.startswith(b"PK"):
        raise ValueError(f"{ARCHIVE_URL} did not return a zip file")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_bytes(response.content)
    partial.replace(path)
    return path


def _integer(text: str, low: int, high: int) -> int | None:
    """Parse a whole number in range; the file also has '?', '19--' and '8-Jul'."""
    text = text.strip()
    if not text.isdigit():
        return None
    value = int(text)
    return value if low <= value <= high else None


def _number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _specimen(row: dict[str, str]) -> dict[str, Any]:
    # scientificName is malformed on some rows, so build it from its parts.
    species = f"{row['Genus'].strip()} {row['specificEpithet'].strip()}"
    return {
        "catalog_number": row["catalogNumber"],
        "family": row["Family"],
        "species": species,
        "scientific_name": f"{species} {row['InfraspecificEpithet'].strip()}".strip(),
        "state": STATES[row["state/province"]],
        "county": row["county"].strip() or None,
        "locality": row["locality"].strip() or None,
        "lat": _number(row["decimalLatitude"]),
        "lon": _number(row["decimalLongitude"]),
        "elevation_m": _number(row["minimumElevationInMeters"]),
        "year": _integer(row["year"], 1800, 2018),
        "month": _integer(row["month"], 1, 12),
        "day": _integer(row["day"], 1, 31),
        "source_id": SOURCE_ID,
    }


def parse_archive(path: Path) -> list[dict[str, Any]]:
    """Return the Oregon and Washington records as ``specimens`` table rows."""
    with zipfile.ZipFile(path) as archive:
        names = [
            n for n in archive.namelist() if not n.startswith("__MACOSX") and not n.endswith("/")
        ]
        if len(names) != 1:
            raise ValueError(f"expected one data file in {path}, found {names}")
        text = archive.read(names[0]).decode("latin-1")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    return [_specimen(row) for row in reader if row["state/province"] in STATES]
