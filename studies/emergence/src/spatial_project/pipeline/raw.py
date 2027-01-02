"""Fetch nodes. Each returns a path in ``data/raw/``; names end in ``_raw``."""

from __future__ import annotations

from pathlib import Path

from spatial_project import store
from spatial_project.config import Settings
from spatial_project.datasources.geonames.fetch import fetch_towns
from spatial_project.datasources.inaturalist.fetch import fetch_observations, fetch_taxa
from spatial_project.datasources.natural_earth.fetch import THEMES, fetch_theme
from spatial_project.datasources.terrain_tiles.fetch import fetch_elevation
from spatial_project.provenance.models import Registry


def observations_raw(settings: Settings, registry: Registry) -> Path:
    return fetch_observations(settings, registry)


def taxa_raw(settings: Settings, registry: Registry) -> Path:
    return fetch_taxa(settings, registry)


def elevation_raw(settings: Settings, registry: Registry) -> Path:
    t = settings.terrain
    return fetch_elevation(settings, registry, "detail", t.bbox, t.zoom)


def elevation_wide_raw(settings: Settings, registry: Registry) -> Path:
    return fetch_elevation(
        settings, registry, "wide", settings.map_bbox, settings.terrain.wide_zoom
    )


def natural_earth_raw(settings: Settings, registry: Registry) -> dict[str, Path]:
    return {t: fetch_theme(settings, registry, t) for t in THEMES}


def towns_raw(settings: Settings, registry: Registry) -> Path:
    return fetch_towns(settings, registry)


def retrieved(
    settings: Settings,
    observations_raw: Path,
    taxa_raw: Path,
    elevation_raw: Path,
    elevation_wide_raw: Path,
    natural_earth_raw: dict[str, Path],
    towns_raw: Path,
) -> dict[str, str]:
    """Fetch date per source id, read from the sidecars once everything is fetched."""
    del observations_raw, taxa_raw, elevation_raw, elevation_wide_raw, natural_earth_raw, towns_raw
    return store.retrieved_dates(settings.raw_dir)
