"""Fetch the elevation tiles over a bbox and store one cropped int16 mosaic (``.npy``)."""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

import numpy as np
from PIL import Image

from spatial_project import store
from spatial_project.datasources.terrain_tiles.client import SOURCE_ID, TILE, decode, pixel_window
from spatial_project.http import create_session

if TYPE_CHECKING:
    from pathlib import Path

    from spatial_project.config import Settings
    from spatial_project.geojson import BBox
    from spatial_project.provenance.models import Registry


def fetch_elevation(
    settings: Settings,
    registry: Registry,
    name: str,
    bbox: BBox,
    z: int,
    *,
    session: Any = None,
) -> Path:
    src = registry.source(SOURCE_ID)
    dest = settings.raw_dir / "terrain_tiles" / f"{name}.npy"
    params = {"zoom": z, "bbox": list(bbox)}
    if store.is_fresh(dest, src.ttl_days, params=params):
        return dest
    x0, y0, x1, y1 = pixel_window(bbox, z)
    http = session or create_session()
    tiles = [
        (tx, ty)
        for ty in range(y0 // TILE, (y1 - 1) // TILE + 1)
        for tx in range(x0 // TILE, (x1 - 1) // TILE + 1)
    ]

    def one(t: tuple[int, int]) -> np.ndarray:
        resp = http.get(src.url.format(z=z, x=t[0], y=t[1]))
        resp.raise_for_status()
        return decode(np.asarray(Image.open(io.BytesIO(resp.content)).convert("RGB")))

    tx0, ty0 = tiles[0]
    mosaic = np.zeros(((tiles[-1][1] - ty0 + 1) * TILE, (tiles[-1][0] - tx0 + 1) * TILE))
    with ThreadPoolExecutor(6) as pool:
        for (tx, ty), a in zip(tiles, pool.map(one, tiles), strict=True):
            r, c = (ty - ty0) * TILE, (tx - tx0) * TILE
            mosaic[r : r + TILE, c : c + TILE] = a
    oy, ox = y0 - ty0 * TILE, x0 - tx0 * TILE
    crop = np.rint(mosaic[oy : oy + y1 - y0, ox : ox + x1 - x0]).astype(np.int16)
    buf = io.BytesIO()
    np.save(buf, crop)
    return store.write(
        src.id,
        src.url,
        dest,
        buf.getvalue(),
        params=params,
        license=src.license,
        attribution=src.attribution,
    )
