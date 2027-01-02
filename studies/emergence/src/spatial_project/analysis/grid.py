"""Equal-area hexagons (pointy top) in the project's equal-area CRS."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from pyproj import Transformer
from shapely.geometry import Polygon, box, mapping

from spatial_project.geojson import BBox


def axial(x: np.ndarray, y: np.ndarray, width: float) -> tuple[np.ndarray, np.ndarray]:
    """Axial ``q, r`` of the hexagon (``width`` between flat sides) holding each point."""
    size = width / math.sqrt(3)
    q = (math.sqrt(3) / 3 * x - y / 3) / size
    r = (2 / 3 * y) / size
    s = -q - r
    rq, rr, rs = np.rint(q), np.rint(r), np.rint(s)
    dq, dr, ds = abs(rq - q), abs(rr - r), abs(rs - s)
    fix_q = (dq > dr) & (dq > ds)
    fix_r = ~fix_q & (dr > ds)
    return (
        np.where(fix_q, -rr - rs, rq).astype(int),
        np.where(fix_r, -rq - rs, rr).astype(int),
    )


def centre(q: int, r: int, width: float) -> tuple[float, float]:
    return width * (q + r / 2), width / math.sqrt(3) * 1.5 * r


def assign(
    lon: np.ndarray, lat: np.ndarray, crs: str, width: float, bbox: BBox
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Hexagon index of each point, and the used hexagons as lon/lat features cut to ``bbox``."""
    fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    back = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    x, y = fwd.transform(lon, lat)
    qr = np.stack(axial(np.asarray(x), np.asarray(y), width), axis=1)
    cells, index = np.unique(qr, axis=0, return_inverse=True)
    radius = width / math.sqrt(3)
    clip = box(*bbox)
    feats = []
    for i, (q, r) in enumerate(cells.tolist()):
        cx, cy = centre(q, r, width)
        ring = [
            back.transform(
                cx + radius * math.sin(math.radians(60 * k)),
                cy + radius * math.cos(math.radians(60 * k)),
            )
            for k in range(6)
        ]
        geom = mapping(Polygon(ring).intersection(clip))
        feats.append({"type": "Feature", "properties": {"hex": i}, "geometry": geom})
    return index.reshape(-1), feats
