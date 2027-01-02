"""Settings from ``project.toml``. Every path and number the pipeline needs comes from here."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from spatial_project.site.manifest import MAX_BYTES, MAX_FILES, MAX_LAYER_BYTES

PROJECT_FILE = "project.toml"
SOURCES_FILE = "sources.toml"


class AOI(BaseModel):
    bbox: tuple[float, float, float, float]


class InaturalistConfig(BaseModel):
    place_ids: list[int]
    interval_s: float = Field(default=1.5, ge=1.0)


class RecordsConfig(BaseModel):
    bbox: tuple[float, float, float, float]
    max_accuracy_m: float
    immature_share: float
    min_annotated: int


class GridConfig(BaseModel):
    hex_width_m: float
    min_group_records: int
    min_species_records: int
    first_flight_quantile: float


class TerrainConfig(BaseModel):
    zoom: int
    bbox: tuple[float, float, float, float]
    wide_zoom: int


class PageConfig(BaseModel):
    id: str
    title: str
    file: str


class LayerConfig(BaseModel):
    """One map layer. ``file`` is relative to ``data/processed/site/``."""

    id: str
    title: str
    file: str
    type: Literal["fill", "line", "circle"]
    sources: list[str]
    max_bytes: int | None = None


class SiteConfig(BaseModel):
    title: str | None = None
    max_files: int = MAX_FILES
    max_bytes: int = MAX_BYTES
    max_layer_bytes: int = MAX_LAYER_BYTES


class Settings(BaseModel):
    root: Path
    data_dir: Path
    name: str
    title: str
    crs_area: str
    aoi: AOI
    inaturalist: InaturalistConfig
    records: RecordsConfig
    grid: GridConfig
    terrain: TerrainConfig
    site: SiteConfig
    page: list[PageConfig]
    layer: list[LayerConfig]

    @property
    def map_bbox(self) -> tuple[float, float, float, float]:
        """Everything the map can show."""
        return self.aoi.bbox

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        """The study area the records come from."""
        return self.records.bbox

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def site_data_dir(self) -> Path:
        return self.data_dir / "processed" / "site"

    @property
    def sources_file(self) -> Path:
        return self.root / SOURCES_FILE


def find_root(start: Path | None = None) -> Path:
    """The nearest directory at or above ``start`` holding ``project.toml``."""
    here = (start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / PROJECT_FILE).is_file():
            return d
    raise FileNotFoundError(f"no {PROJECT_FILE} at or above {here}")


def load_settings(root: Path | None = None, *, data_dir: Path | None = None) -> Settings:
    root = root or find_root()
    with (root / PROJECT_FILE).open("rb") as f:
        doc: dict[str, Any] = tomllib.load(f)
    return Settings.model_validate({**doc, "root": root, "data_dir": data_dir or root / "data"})
