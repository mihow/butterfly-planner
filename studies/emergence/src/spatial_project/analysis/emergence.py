"""First-flight dates and the numbers shown on the page."""

from __future__ import annotations

from typing import Any

import numpy as np

from spatial_project.analysis.records import Records
from spatial_project.provenance.models import Figure

LOW_M, HIGH_M, MIN_BAND = 300, 1200, 30


def first_flight_day(days: np.ndarray, quantile: float) -> int:
    """The first day by which at least ``quantile`` of the records had occurred."""
    d = np.sort(days)
    return int(d[max(0, int(np.ceil(quantile * len(d))) - 1)])


def elevation_lags(rec: Records, quantile: float, butterfly: bool) -> list[int]:
    """Days each species starts later above ``HIGH_M`` than below ``LOW_M``."""
    group = np.array([t["butterfly"] for t in rec.taxa])
    out = []
    for sp in np.flatnonzero(group == butterfly):
        mine = rec.species == sp
        low, high = mine & (rec.elev < LOW_M), mine & (rec.elev > HIGH_M)
        if low.sum() >= MIN_BAND and high.sum() >= MIN_BAND:
            out.append(
                first_flight_day(rec.day[high], quantile) - first_flight_day(rec.day[low], quantile)
            )
    return out


def figures(rec: Records, quantile: float, n_hex: int) -> list[Figure]:
    is_bfly = np.array([t["butterfly"] for t in rec.taxa], dtype=bool)
    common: dict[str, Any] = {
        "unit": "count",
        "kind": "modelled",
        "source_ids": ["inaturalist"],
        "method_id": "adult_filter",
    }
    figs = [
        Figure(id="n_records", label="Adult records on the map", value=len(rec), **common),
        Figure(id="n_hexes", label="Hexagons with records", value=n_hex, **common),
        Figure(id="n_butterflies", label="Butterfly species", value=int(is_bfly.sum()), **common),
        Figure(id="n_moths", label="Moth species", value=int((~is_bfly).sum()), **common),
    ]
    for key, flag in (("butterflies", True), ("moths", False)):
        lags = elevation_lags(rec, quantile, flag)
        if not lags:
            continue
        for suffix, label, value in (
            (
                "lag",
                "Median delay of first flight, high against low ground",
                float(np.median(lags)),
            ),
            ("lag_n", "Species compared", len(lags)),
        ):
            figs.append(
                Figure(
                    id=f"{key}_{suffix}",
                    label=f"{label} ({key})",
                    value=value,
                    unit="days" if suffix == "lag" else "count",
                    kind="modelled",
                    source_ids=["inaturalist", "terrain_tiles"],
                    method_id="elevation_lag",
                )
            )
    return figs
