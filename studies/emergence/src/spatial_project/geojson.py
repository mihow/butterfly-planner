"""GeoJSON coordinate walking and bounding boxes. Standard library only.

Shared by ``geo.aoi`` (which also uses shapely), ``site.manifest`` and
``provenance.validate`` (both stdlib-only).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

BBox = tuple[float, float, float, float]


def iter_coords(geom: dict[str, Any]) -> Iterator[tuple[float, float]]:
    """Every (x, y) in a GeoJSON geometry, at any nesting depth.

    Raises ``TypeError`` or ``IndexError`` on malformed coordinates.
    """

    def walk(c: Any) -> Iterator[tuple[float, float]]:
        if c and isinstance(c[0], int | float):
            yield float(c[0]), float(c[1])
        else:
            for part in c:
                yield from walk(part)

    if geom.get("type") == "GeometryCollection":
        for g in geom.get("geometries", []):
            yield from iter_coords(g)
    else:
        yield from walk(geom.get("coordinates", []))


def features_of(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """The features of a FeatureCollection, or ``[doc]`` for a single Feature."""
    return doc["features"] if doc.get("type") == "FeatureCollection" else [doc]


def bbox_of(features: Iterable[dict[str, Any]]) -> BBox:
    """West, south, east, north of every coordinate in ``features``."""
    xs: list[float] = []
    ys: list[float] = []
    for feat in features:
        if feat.get("geometry"):
            for x, y in iter_coords(feat["geometry"]):
                xs.append(x)
                ys.append(y)
    if not xs:
        raise ValueError("no coordinates")
    return min(xs), min(ys), max(xs), max(ys)
