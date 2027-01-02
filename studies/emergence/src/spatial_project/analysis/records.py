"""Observations to adult flight records: species, day of year, elevation."""

from __future__ import annotations

import calendar
import csv
import io
from dataclasses import dataclass
from typing import Any

import numpy as np

from spatial_project.config import RecordsConfig
from spatial_project.datasources.inaturalist.client import BUTTERFLIES
from spatial_project.datasources.terrain_tiles.client import pixel_window, to_pixel
from spatial_project.geojson import BBox

IMMATURE = {"larva", "pupa", "egg", "juvenile"}
#: First day (1-366, leap-year calendar) of each month, so 1 March is always day 61.
MONTH_START = [sum(calendar.monthrange(2024, m)[1] for m in range(1, k)) for k in range(1, 13)]


@dataclass
class Records:
    """Parallel arrays, one entry per adult record, ordered by day of year."""

    lon: np.ndarray
    lat: np.ndarray
    day: np.ndarray  # 1-366 on a leap-year calendar
    year: np.ndarray
    species: np.ndarray  # index into ``taxa``
    elev: np.ndarray  # metres
    taxa: list[dict[str, Any]]

    def __len__(self) -> int:
        return len(self.lon)


def day_of_year(iso: str) -> int:
    """Day 1-366 of ``YYYY-MM-DD`` on a leap-year calendar."""
    return MONTH_START[int(iso[5:7]) - 1] + int(iso[8:10])


def parse_csv(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def species_index(taxa: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[int, int]]:
    """Species sorted by id with names, family and group, and ``taxon id -> index``."""
    families = {
        f["id"]: f.get("preferred_common_name") or f["name"]
        for f in taxa["families"]
        if f["rank"] == "family"
    }
    out = []
    for t in sorted(taxa["species"], key=lambda t: t["id"]):
        if t["rank"] != "species":
            continue
        out.append(
            {
                "id": t["id"],
                "name": t["name"],
                "common": t.get("preferred_common_name") or "",
                "family": next((families[a] for a in t["ancestor_ids"] if a in families), ""),
                "butterfly": BUTTERFLIES in t["ancestor_ids"],
            }
        )
    return out, {t["id"]: i for i, t in enumerate(out)}


def adults_only_species(rows: list[tuple[int, str]], cfg: RecordsConfig) -> set[int]:
    """Species whose unmarked records cannot be assumed adult (see method ``adult_filter``)."""
    marked: dict[int, int] = {}
    immature: dict[int, int] = {}
    for sp, stage in rows:
        if stage:
            marked[sp] = marked.get(sp, 0) + 1
            immature[sp] = immature.get(sp, 0) + (stage in IMMATURE)
    return {
        sp
        for sp, n in marked.items()
        if n >= cfg.min_annotated and immature[sp] / n >= cfg.immature_share
    }


def sample_elevation(
    dem: np.ndarray, bbox: BBox, zoom: int, lon: np.ndarray, lat: np.ndarray
) -> np.ndarray:
    x0, y0, _, _ = pixel_window(bbox, zoom)
    x, y = to_pixel(lon, lat, zoom)
    r = np.clip(np.floor(y).astype(int) - y0, 0, dem.shape[0] - 1)
    c = np.clip(np.floor(x).astype(int) - x0, 0, dem.shape[1] - 1)
    return dem[r, c]


def build(
    rows: list[dict[str, str]],
    taxa: dict[str, Any],
    dem: np.ndarray,
    dem_bbox: BBox,
    zoom: int,
    cfg: RecordsConfig,
) -> Records:
    """Adult records identified to species, inside ``cfg.bbox``, accurate enough, by day."""
    species, by_id = species_index(taxa)
    kept: list[tuple[int, str, dict[str, str]]] = []
    for r in rows:
        sp = next(
            (by_id[int(t)] for t in reversed(r["taxon_path"].split("/")) if int(t) in by_id), None
        )
        if sp is not None:
            kept.append((sp, r["life_stage"], r))
    strict = adults_only_species([(sp, st) for sp, st, _ in kept], cfg)
    w, s, e, n = cfg.bbox
    table = []
    for sp, stage, r in kept:
        if stage in IMMATURE or (sp in strict and stage != "adult"):
            continue
        if r["accuracy_m"] and float(r["accuracy_m"]) > cfg.max_accuracy_m:
            continue
        lon, lat = float(r["lon"]), float(r["lat"])
        if w <= lon <= e and s <= lat <= n:
            d = r["observed_on"]
            table.append((day_of_year(d), sp, lon, lat, int(d[:4])))
    table.sort()
    a = np.array(table, dtype=float).reshape(-1, 5)
    used = np.unique(a[:, 1].astype(int))
    remap = np.zeros(len(species), dtype=int)
    remap[used] = np.arange(len(used))
    lon, lat = a[:, 2], a[:, 3]
    return Records(
        lon=lon,
        lat=lat,
        day=a[:, 0].astype(int),
        year=a[:, 4].astype(int),
        species=remap[a[:, 1].astype(int)],
        elev=np.maximum(0, sample_elevation(dem, dem_bbox, zoom, lon, lat)),
        taxa=[species[i] for i in used],
    )
