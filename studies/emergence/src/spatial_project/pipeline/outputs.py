"""Writer nodes: the only code that writes to ``data/processed/``."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from spatial_project.analysis.records import Records
from spatial_project.config import Settings
from spatial_project.datasources.terrain_tiles.client import pixel_window, to_lonlat
from spatial_project.geo.simplify import feature_collection, geojson_problems, simplify_to_budget
from spatial_project.geojson import BBox
from spatial_project.provenance.models import Figure, Registry
from spatial_project.store import dumps

LAYER_BUDGET = 400_000
ELEV_STEP_M = 20


def _write_layer(settings: Settings, layer_id: str, doc: dict[str, Any], budget: int) -> Path:
    problems = geojson_problems(doc)
    if problems:
        raise ValueError(f"layer {layer_id}: " + "; ".join(problems[:5]))
    path = settings.site_data_dir / next(x.file for x in settings.layer if x.id == layer_id)
    fitted, _ = simplify_to_budget(doc, budget, decimals=4)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ",\n".join(dumps(f) for f in fitted["features"])
    path.write_text(
        '{"type":"FeatureCollection","features":[\n' + lines + "\n]}\n", encoding="utf-8"
    )
    return path


def _write_json(path: Path, obj: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def _b64(a: np.ndarray, dtype: str) -> str:
    return base64.b64encode(a.astype(dtype).tobytes()).decode()


def write_basemap(basemap: dict[str, dict[str, Any]], settings: Settings) -> list[Path]:
    return [_write_layer(settings, k, doc, LAYER_BUDGET) for k, doc in basemap.items()]


def write_hexes_layer(
    hexagons: tuple[np.ndarray, list[dict[str, Any]]], settings: Settings
) -> Path:
    return _write_layer(settings, "hexes", feature_collection(hexagons[1]), 1_000_000)


def write_relief(
    relief_images: dict[str, tuple[np.ndarray, BBox, int]], settings: Settings
) -> Path:
    """``relief*.jpg`` (Web Mercator) and ``relief.json`` with the corners of each."""
    settings.site_data_dir.mkdir(parents=True, exist_ok=True)
    corners = {}
    for name, (rgb, bbox, z) in relief_images.items():
        Image.fromarray(rgb).save(
            settings.site_data_dir / f"{name}.jpg", quality=72, optimize=True, progressive=True
        )
        x0, y0, x1, y1 = pixel_window(bbox, z)
        (w, n), (e, s) = to_lonlat(x0, y0, z), to_lonlat(x1, y1, z)
        corners[name] = [[w, n], [e, n], [e, s], [w, s]]
    return _write_json(settings.site_data_dir / "relief.json", corners)


def write_records(
    records: Records, hexagons: tuple[np.ndarray, list[dict[str, Any]]], settings: Settings
) -> Path:
    """``records/<column>.json`` (base64 little-endian arrays, one file per column, each
    under 1 MB) and ``records/index.json`` (species, day offsets, scales).

    Records are ordered by day, so the day needs no column: day ``d`` is rows
    ``day_offsets[d - 1]`` to ``day_offsets[d]``.
    """
    folder = settings.site_data_dir / "records"
    w, s, e, n = settings.bbox
    columns = {
        "lon": ("<u2", np.rint((records.lon - w) / (e - w) * 65535)),
        "lat": ("<u2", np.rint((records.lat - s) / (n - s) * 65535)),
        "species": ("<u2", records.species),
        "hex": ("<u2", hexagons[0]),
        "elev": ("<u1", np.clip(np.rint(records.elev / ELEV_STEP_M), 0, 255)),
    }
    for name, (dtype, values) in columns.items():
        _write_json(folder / f"{name}.json", {"dtype": dtype, "data": _b64(values, dtype)})
    offsets = np.searchsorted(records.day, np.arange(1, 368))
    g = settings.grid
    return _write_json(
        folder / "index.json",
        {
            "count": len(records),
            "bbox": list(settings.bbox),
            "map_bbox": list(settings.map_bbox),
            "years": [int(records.year.min()), int(records.year.max())],
            "elev_step_m": ELEV_STEP_M,
            "hexes": len(hexagons[1]),
            "min_group_records": g.min_group_records,
            "min_species_records": g.min_species_records,
            "first_flight_quantile": g.first_flight_quantile,
            "columns": list(columns),
            "day_offsets": offsets.tolist(),
            "species": [
                [t["id"], t["name"], t["common"], t["family"], int(t["butterfly"])]
                for t in records.taxa
            ],
        },
    )


def write_figures(all_figures: list[Figure], settings: Settings) -> Path:
    return _write_json(
        settings.site_data_dir / "figures.json", {"figures": [f.to_json() for f in all_figures]}
    )


def write_sources(registry: Registry, retrieved: dict[str, str], settings: Settings) -> Path:
    return _write_json(
        settings.site_data_dir / "sources.json",
        {
            "sources": [
                {**s.model_dump(mode="json", exclude_none=True), "retrieved": retrieved.get(s.id)}
                for s in registry.sources
            ],
            "methods": [m.model_dump() for m in registry.methods],
        },
    )
