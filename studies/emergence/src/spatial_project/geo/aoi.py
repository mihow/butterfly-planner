"""Area of interest helpers. All coordinates are lon/lat (EPSG:4326)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from shapely.geometry import box, mapping, shape

from spatial_project.geojson import BBox, bbox_of, iter_coords

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["BBox", "bbox_of", "clip_features", "iter_coords", "within"]


def within(bbox_inner: BBox, bbox_outer: BBox, pad: float = 0.0) -> bool:
    w, s, e, n = bbox_outer
    iw, is_, ie, in_ = bbox_inner
    return iw >= w - pad and is_ >= s - pad and ie <= e + pad and in_ <= n + pad


def clip_features(features: Iterable[dict[str, Any]], bbox: BBox) -> list[dict[str, Any]]:
    """Features intersected with ``bbox``; features entirely outside are dropped."""
    clip = box(*bbox)
    out: list[dict[str, Any]] = []
    for feat in features:
        geom = shape(feat["geometry"])
        if not geom.intersects(clip):
            continue
        if not clip.contains(geom):
            cut = geom.intersection(clip)
            # Drop slivers that touch the edge only (a polygon reduced to a line or point).
            if cut.is_empty or cut.area == 0 < geom.area or cut.length == 0 < geom.length:
                continue
            geom = cut
        out.append({**feat, "geometry": mapping(geom)})
    return out
