"""Raw files to records, hexagons and basemap features (lon/lat, attributes whitelisted)."""

from __future__ import annotations

import gzip
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from spatial_project.analysis import emergence, grid, labels, relief
from spatial_project.analysis.records import Records, build, parse_csv
from spatial_project.config import Settings
from spatial_project.datasources.geonames.fetch import read_towns
from spatial_project.datasources.natural_earth.fetch import read_features
from spatial_project.geo.aoi import BBox, clip_features
from spatial_project.geo.simplify import feature_collection
from spatial_project.provenance.models import Figure

ROAD_TYPES = {"Freeway", "Primary", "Secondary", "Tollway"}


def elevation(elevation_raw: Path) -> np.ndarray:
    return np.load(elevation_raw)


def records(
    observations_raw: Path, taxa_raw: Path, elevation: np.ndarray, settings: Settings
) -> Records:
    rows = parse_csv(gzip.decompress(observations_raw.read_bytes()).decode())
    taxa = json.loads(taxa_raw.read_text(encoding="utf-8"))
    return build(
        rows, taxa, elevation, settings.terrain.bbox, settings.terrain.zoom, settings.records
    )


def hexagons(records: Records, settings: Settings) -> tuple[np.ndarray, list[dict[str, Any]]]:
    return grid.assign(
        records.lon, records.lat, settings.crs_area, settings.grid.hex_width_m, settings.bbox
    )


def all_figures(
    records: Records, hexagons: tuple[np.ndarray, list[dict[str, Any]]], settings: Settings
) -> list[Figure]:
    return emergence.figures(records, settings.grid.first_flight_quantile, len(hexagons[1]))


def relief_images(
    elevation: np.ndarray, elevation_wide_raw: Path, settings: Settings
) -> dict[str, tuple[np.ndarray, BBox, int]]:
    """Shaded relief by file name, with the bbox and zoom each was drawn at."""
    t = settings.terrain
    out = {}
    for name, dem, bbox, zoom in (
        ("relief", elevation, t.bbox, t.zoom),
        ("relief_wide", np.load(elevation_wide_raw), settings.map_bbox, t.wide_zoom),
    ):
        mid = math.radians((bbox[1] + bbox[3]) / 2)
        out[name] = (
            relief.shaded_relief(dem, 156_543.03 * math.cos(mid) / 2**zoom),
            bbox,
            zoom,
        )
    return out


def basemap(
    natural_earth_raw: dict[str, Path], towns_raw: Path, settings: Settings
) -> dict[str, dict[str, Any]]:
    """Basemap FeatureCollections by layer id, with only the attributes the map uses."""
    wide = {"states", "borders"}  # lines may run on past the detailed relief
    raw = {
        k: clip_features(
            read_features(p), settings.map_bbox if k in wide else settings.terrain.bbox
        )
        for k, p in natural_earth_raw.items()
    }

    def keep(feats: list[dict[str, Any]], *names: str) -> list[dict[str, Any]]:
        return [{**f, "properties": {n: f["properties"].get(n) for n in names}} for f in feats]

    roads = [f for f in raw["roads"] if f["properties"]["type"] in ROAD_TYPES]
    for f in roads:
        f["properties"]["major"] = f["properties"]["type"] == "Freeway"
    cities = [
        {
            "name": f["properties"]["name"],
            "rank": int(f["properties"]["scalerank"]),
            "lon": f["geometry"]["coordinates"][0],
            "lat": f["geometry"]["coordinates"][1],
        }
        for f in raw["places"]
    ]
    cities.sort(key=lambda c: (c["rank"], c["name"]))
    places = [
        {
            "type": "Feature",
            "properties": {"name": p["name"], "rank": p["rank"]},
            "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
        }
        for p in labels.add_towns(cities, read_towns(towns_raw, settings.bbox))
    ]
    layers = {
        "states": keep(raw["states"] + raw["borders"]),
        "rivers": keep(raw["rivers"] + raw["rivers_na"], "name"),
        "lakes": keep(raw["lakes"] + raw["lakes_na"], "name"),
        "roads": keep(roads, "major"),
        "places": places,
        "peaks": [
            {
                **f,
                "properties": {
                    "name": f["properties"]["name"],
                    "elev_m": int(f["properties"]["elevation"]),
                },
            }
            for f in raw["peaks"]
            if f["properties"].get("name")
        ],
    }
    return {k: feature_collection(v) for k, v in layers.items()}
