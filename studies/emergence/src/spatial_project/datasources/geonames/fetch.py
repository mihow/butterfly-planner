"""Fetch the GeoNames places with 500 or more people and read those in a country."""

from __future__ import annotations

import io
import zipfile
from typing import TYPE_CHECKING, Any

from spatial_project import store

if TYPE_CHECKING:
    from pathlib import Path

    from spatial_project.config import Settings
    from spatial_project.geojson import BBox
    from spatial_project.provenance.models import Registry

SOURCE_ID = "geonames"
NAME, LAT, LON, FEATURE, COUNTRY, POPULATION = 1, 4, 5, 7, 8, 14  # columns of the dump
SKIP = {"PPLX", "PPLQ", "PPLH"}  # parts of towns, abandoned and historical places


def fetch_towns(settings: Settings, registry: Registry) -> Path:
    src = registry.source(SOURCE_ID)
    return store.fetch(
        src.id,
        src.url,
        settings.raw_dir / "geonames" / "cities500.zip",
        root=settings.root,
        ttl_days=src.ttl_days,
        license=src.license,
        attribution=src.attribution,
    )


def read_towns(path: Path, bbox: BBox, country: str = "US") -> list[dict[str, Any]]:
    """``name, lon, lat, population`` of towns inside ``bbox``, largest first."""
    w, s, e, n = bbox
    out = []
    with zipfile.ZipFile(path) as z, z.open("cities500.txt") as f:
        for line in io.TextIOWrapper(f, encoding="utf-8"):
            c = line.split("\t")
            lon, lat = float(c[LON]), float(c[LAT])
            if c[COUNTRY] == country and c[FEATURE] not in SKIP and w <= lon <= e and s <= lat <= n:
                out.append(
                    {"name": c[NAME], "lon": lon, "lat": lat, "population": int(c[POPULATION])}
                )
    return sorted(out, key=lambda t: (-t["population"], t["name"]))
