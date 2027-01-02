"""Fetch Natural Earth shapefiles and read them as GeoJSON features."""

from __future__ import annotations

import io
import zipfile
from typing import TYPE_CHECKING, Any

import shapefile

from spatial_project import store

if TYPE_CHECKING:
    from pathlib import Path

    from spatial_project.config import Settings
    from spatial_project.provenance.models import Registry

SOURCE_ID = "natural_earth"
THEMES = {
    "states": "cultural/ne_10m_admin_1_states_provinces_lines",
    "borders": "cultural/ne_10m_admin_0_boundary_lines_land",
    "peaks": "physical/ne_10m_geography_regions_elevation_points",
    "roads": "cultural/ne_10m_roads_north_america",
    "places": "cultural/ne_10m_populated_places_simple",
    "rivers": "physical/ne_10m_rivers_lake_centerlines",
    "rivers_na": "physical/ne_10m_rivers_north_america",
    "lakes": "physical/ne_10m_lakes",
    "lakes_na": "physical/ne_10m_lakes_north_america",
}


def fetch_theme(settings: Settings, registry: Registry, theme: str) -> Path:
    src = registry.source(SOURCE_ID)
    return store.fetch(
        src.id,
        f"{src.url}{THEMES[theme]}.zip",
        settings.raw_dir / "natural_earth" / f"{theme}.zip",
        root=settings.root,
        ttl_days=src.ttl_days,
        license=src.license,
        attribution=src.attribution,
    )


def read_features(path: Path) -> list[dict[str, Any]]:
    """Every feature of the one shapefile in ``path``, attribute names in lower case."""
    with zipfile.ZipFile(path) as z:
        stem = next(n[:-4] for n in z.namelist() if n.endswith(".shp"))
        parts = {ext: io.BytesIO(z.read(f"{stem}.{ext}")) for ext in ("shp", "dbf", "shx")}
    out = []
    with shapefile.Reader(
        shp=parts["shp"],
        dbf=parts["dbf"],
        shx=parts["shx"],
        encoding="utf-8",
        encodingErrors="replace",
    ) as r:
        for shape, record in zip(r.iterShapes(), r.iterRecords(), strict=True):
            if shape is None or record is None or shape.shapeType == shapefile.NULL:
                continue
            props = {k.lower(): v for k, v in record.as_dict().items()}
            out.append(
                {"type": "Feature", "properties": props, "geometry": shape.__geo_interface__}
            )
    return out
