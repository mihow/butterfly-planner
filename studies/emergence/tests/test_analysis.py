"""Record filtering, hexagons, first-flight dates and elevation."""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
import pytest
from pyproj import Transformer
from shapely.geometry import Point, shape

from spatial_project.analysis import emergence, grid, labels, records, relief
from spatial_project.analysis.records import Records
from spatial_project.config import RecordsConfig
from spatial_project.datasources.terrain_tiles.client import (
    decode,
    pixel_window,
    to_lonlat,
    to_pixel,
)

BOX = (-124.9, 40.4, -116.4, 49.05)
CFG = RecordsConfig(bbox=BOX, max_accuracy_m=5000, immature_share=0.1, min_annotated=10)
TAXA = {
    "families": [
        {
            "id": 50,
            "name": "Papilionidae",
            "rank": "family",
            "preferred_common_name": "Swallowtails",
        },
        {"id": 60, "name": "Erebidae", "rank": "family"},
    ],
    "species": [
        {"id": 51, "name": "Papilio a", "rank": "species", "ancestor_ids": [47224, 50, 51]},
        {"id": 61, "name": "Moth b", "rank": "species", "ancestor_ids": [60, 61]},
        {"id": 62, "name": "Genus", "rank": "genus", "ancestor_ids": [60, 62]},
    ],
}


def row(path: str = "47224/50/51", **kw: Any) -> dict[str, str]:
    base = {"id": "1", "taxon_path": path, "observed_on": "2024-06-01", "lat": "45.0",
            "lon": "-121.0", "accuracy_m": "", "life_stage": ""}  # fmt: skip
    return {**base, **{k: str(v) for k, v in kw.items()}}


def build(rows: list[dict[str, str]]) -> Records:
    x0, y0, x1, y1 = pixel_window(BOX, 4)
    dem = np.full((y1 - y0, x1 - x0), 500, dtype=np.int16)
    return records.build(rows, TAXA, dem, BOX, 4, CFG)


@pytest.mark.parametrize(
    ("iso", "day"), [("2023-01-01", 1), ("2023-03-01", 61), ("2024-03-01", 61), ("2023-12-31", 366)]
)
def test_day_is_the_same_in_every_year(iso: str, day: int) -> None:
    assert records.day_of_year(iso) == day


def test_filters() -> None:
    rec = build(
        [
            row(),
            row("47224/50/51/511", observed_on="2024-01-05"),  # a subspecies counts as its species
            row("60/62"),  # only to genus
            row(life_stage="larva"),
            row(accuracy_m=9000),
            row(lat=39.0),
            row("60/61"),
        ]
    )
    assert len(rec) == 3
    assert rec.day.tolist() == [5, 153, 153], "ordered by day"
    assert [t["butterfly"] for t in rec.taxa] == [True, False]
    assert rec.taxa[0]["family"] == "Swallowtails"
    assert set(rec.elev.tolist()) == {500}


def test_species_often_seen_as_caterpillars_need_an_adult_mark() -> None:
    moth = "60/61"
    marked = [row(moth, life_stage="larva")] * 2 + [row(moth, life_stage="adult")] * 8
    assert len(build([*marked, row(moth)])) == 8, "the unmarked record is dropped"
    assert len(build([*marked[1:], row(moth)])) == 9, "nine marks are too few to judge"


def test_hexagons_hold_their_points_and_have_equal_area() -> None:
    rng = np.random.default_rng(1)
    lon, lat = rng.uniform(-123, -118, 400), rng.uniform(42, 48, 400)
    index, feats = grid.assign(lon, lat, "EPSG:5070", 25_000, BOX)
    to_m = Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    for i in range(0, 400, 7):
        ring = shape(feats[index[i]]["geometry"])
        assert ring.buffer(1e-3).contains(Point(lon[i], lat[i]))
    want = 25_000**2 * 3**0.5 / 2
    for f in feats[:20]:
        xy = [to_m.transform(*c) for c in f["geometry"]["coordinates"][0]]
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in itertools.pairwise(xy))) / 2
        assert area == pytest.approx(want, rel=1e-3)


def test_first_flight_day() -> None:
    assert emergence.first_flight_day(np.arange(1, 101), 0.10) == 10
    assert emergence.first_flight_day(np.array([200]), 0.10) == 200


def test_elevation_lag_compares_a_species_with_itself() -> None:
    low, high = np.arange(100, 140), np.arange(130, 170)
    rec = Records(
        lon=np.zeros(80), lat=np.zeros(80), day=np.concatenate([low, high]),
        year=np.full(80, 2024), species=np.zeros(80, dtype=int),
        elev=np.repeat([100, 1500], 40),
        taxa=[{"butterfly": True}],
    )  # fmt: skip
    assert emergence.elevation_lags(rec, 0.1, True) == [30]
    figs = {f.id: f.value for f in emergence.figures(rec, 0.1, 3)}
    assert figs["butterflies_lag"] == 30 and figs["n_moths"] == 0
    assert "moths_lag" not in figs, "no number without species to compare"


def test_tile_arithmetic() -> None:
    x, y = to_pixel(-121.5, 45.25, 8)
    assert to_lonlat(float(x), float(y), 8) == pytest.approx((-121.5, 45.25))
    assert decode(np.array([[[131, 232, 0]]], dtype=np.uint8))[0, 0] == 1000


def test_relief_shades_land_and_not_sea() -> None:
    dem = np.zeros((9, 9))
    assert len(np.unique(relief.shaded_relief(dem, 400).reshape(-1, 3), axis=0)) == 1
    ridge = np.tile(np.array([0, 400, 800, 1200, 1600, 1200, 800, 400, 1]), (9, 1))
    lit = relief.shaded_relief(ridge, 400).astype(int).sum(axis=2)
    assert lit[4, 2] > lit[4, 6], "light comes from the west"


def test_towns_are_spaced_out() -> None:
    city = {"name": "City", "rank": 4, "lon": -122.0, "lat": 45.0}
    towns = [
        {"name": "Suburb", "lon": -122.05, "lat": 45.0, "population": 30_000},
        {"name": "Big", "lon": -122.0, "lat": 45.5, "population": 9_000},
        {"name": "Small", "lon": -122.0, "lat": 45.15, "population": 600},
    ]
    got = [(p["name"], p["rank"]) for p in labels.add_towns([city], towns)]
    assert got == [("City", 4), ("Big", 9), ("Small", 10)]
