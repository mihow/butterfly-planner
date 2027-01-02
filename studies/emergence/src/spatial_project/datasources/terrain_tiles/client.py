"""Web Mercator tile arithmetic and Terrarium decoding. No I/O."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from spatial_project.geojson import BBox

SOURCE_ID = "terrain_tiles"
TILE = 256


def to_pixel(lon: Any, lat: Any, zoom: int) -> tuple[Any, Any]:
    """Global Web Mercator pixel coordinates at ``zoom`` (scalars or arrays)."""
    size = TILE * 2**zoom
    x = (np.asarray(lon, dtype=float) + 180) / 360 * size
    siny = np.sin(np.radians(np.asarray(lat, dtype=float)))
    y = (0.5 - np.log((1 + siny) / (1 - siny)) / (4 * math.pi)) * size
    return x, y


def to_lonlat(x: float, y: float, zoom: int) -> tuple[float, float]:
    """Inverse of :func:`to_pixel` for one pixel corner."""
    size = TILE * 2**zoom
    lat = math.degrees(2 * math.atan(math.exp(math.pi * (1 - 2 * y / size))) - math.pi / 2)
    return x / size * 360 - 180, lat


def pixel_window(bbox: BBox, zoom: int) -> tuple[int, int, int, int]:
    """``x0, y0, x1, y1`` of the bbox in global pixels."""
    w, s, e, n = bbox
    x0, y0 = to_pixel(w, n, zoom)
    x1, y1 = to_pixel(e, s, zoom)
    return math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)


def decode(rgb: np.ndarray) -> np.ndarray:
    """Terrarium RGB to metres."""
    a = rgb.astype(np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
