"""Which small towns get a label: spaced out, so names do not pile up."""

from __future__ import annotations

import math
from typing import Any

#: rank, people at least, km from every place already labelled
TIERS = ((9, 4000, 22.0), (10, 0, 11.0))


def distance_km(a: dict[str, Any], b: dict[str, Any]) -> float:
    """Short-range distance on a sphere, good to well under 1 % at this scale."""
    dx = math.radians(a["lon"] - b["lon"]) * math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return 6371.0 * math.hypot(dx, math.radians(a["lat"] - b["lat"]))


def add_towns(cities: list[dict[str, Any]], towns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``cities`` plus the ``towns`` (largest first) that are far enough from the rest."""
    out = list(cities)
    for rank, people, gap in TIERS:
        for t in towns:
            if t["population"] >= people and all(distance_km(t, p) >= gap for p in out):
                out.append({**t, "rank": rank})
    return out
