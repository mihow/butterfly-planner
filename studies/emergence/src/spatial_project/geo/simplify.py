"""GeoJSON output helpers: rounding, validity checks and simplify-to-budget."""

from __future__ import annotations

import math
from typing import Any

from shapely.errors import ShapelyError
from shapely.geometry import mapping, shape
from shapely.validation import explain_validity

from spatial_project.store import dumps

DEFAULT_DECIMALS = 6


def round_coords(value: Any, decimals: int = DEFAULT_DECIMALS) -> Any:
    if isinstance(value, float):
        return round(value, decimals)
    if isinstance(value, list | tuple):
        return [round_coords(v, decimals) for v in value]
    return value


def feature_collection(features: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": features}


def rounded(doc: dict[str, Any], decimals: int = DEFAULT_DECIMALS) -> dict[str, Any]:
    feats = []
    for f in doc["features"]:
        geom = f.get("geometry")
        if geom is not None:
            geom = {
                "type": geom["type"],
                "coordinates": round_coords(geom["coordinates"], decimals),
            }
        feats.append({"type": "Feature", "properties": f.get("properties") or {}, "geometry": geom})
    return feature_collection(feats)


def geojson_problems(doc: dict[str, Any]) -> list[str]:
    """Structural problems, NaN values and invalid geometries; empty when clean."""
    problems: list[str] = []
    if doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
        return ["not a FeatureCollection"]
    for i, f in enumerate(doc["features"]):
        for k, v in (f.get("properties") or {}).items():
            if isinstance(v, float) and not math.isfinite(v):
                problems.append(f"feature {i}: property {k} is {v}")
        geom = f.get("geometry")
        if geom is None:
            continue
        try:
            g = shape(geom)
        except (ValueError, TypeError, AttributeError, ShapelyError) as exc:
            problems.append(f"feature {i}: unreadable geometry ({exc})")
            continue
        if not g.is_valid:
            problems.append(f"feature {i}: {explain_validity(g)}")
    return problems


def simplify_to_budget(
    doc: dict[str, Any],
    max_bytes: int,
    *,
    decimals: int = DEFAULT_DECIMALS,
    start_tolerance: float = 1e-5,
    factor: float = 2.0,
    max_steps: int = 16,
) -> tuple[dict[str, Any], float]:
    """Round, then simplify with a growing tolerance (degrees) until the JSON fits.

    Returns the document and the tolerance used (0.0 when no simplification was
    needed). Topology is preserved per feature, not across shared edges.
    """
    out = rounded(doc, decimals)
    if len(dumps(out).encode()) <= max_bytes:
        return out, 0.0
    tol = start_tolerance
    for _ in range(max_steps):
        feats = []
        for f in doc["features"]:
            geom = f.get("geometry")
            if geom is not None and geom["type"] not in ("Point", "MultiPoint"):
                geom = mapping(shape(geom).simplify(tol, preserve_topology=True))
            feats.append({**f, "geometry": geom})
        out = rounded(feature_collection(feats), decimals)
        if len(dumps(out).encode()) <= max_bytes:
            return out, tol
        tol *= factor
    raise ValueError(f"could not fit under {max_bytes} bytes (last tolerance {tol / factor:g})")
