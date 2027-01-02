"""What gets published and the budget it must fit, read from ``project.toml``."""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from spatial_project.geojson import BBox, bbox_of, features_of

# Site budget defaults; config.SiteConfig uses the same constants.
MAX_FILES = 100
MAX_BYTES = 5_000_000
MAX_LAYER_BYTES = 1_000_000


@dataclass
class DataEntry:
    src: str  # relative to data/processed/
    dest: str  # relative to site/data/


@dataclass
class Manifest:
    name: str
    title: str
    bbox: BBox
    pages: list[dict[str, Any]]
    layers: list[dict[str, Any]]
    basemap: dict[str, Any]
    max_files: int = MAX_FILES
    max_bytes: int = MAX_BYTES
    max_layer_bytes: int = MAX_LAYER_BYTES
    data: list[DataEntry] = field(default_factory=list)


def _safe_rel(value: str, what: str) -> str:
    p = PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or not value:
        raise ValueError(f"{what} must be a relative path inside the project: {value!r}")
    return p.as_posix()


def _bbox_of_file(path: Path) -> BBox:
    return bbox_of(features_of(json.loads(path.read_text(encoding="utf-8"))))


def load_manifest(root: Path) -> Manifest:
    with (root / "project.toml").open("rb") as f:
        cfg = tomllib.load(f)
    site = cfg.get("site", {})
    aoi = cfg.get("aoi", {})
    if "bbox" in aoi:
        w, s, e, n = (float(v) for v in aoi["bbox"])
        bbox = (w, s, e, n)
    else:
        bbox = _bbox_of_file(root / _safe_rel(aoi["file"], "aoi.file"))
    layers = []
    for layer in cfg.get("layer", []):
        layers.append({**layer, "file": _safe_rel(layer["file"], f"layer {layer.get('id')} file")})
    return Manifest(
        name=cfg["name"],
        title=site.get("title") or cfg["title"],
        bbox=bbox,
        pages=[
            {
                "id": p["id"],
                "title": p["title"],
                "file": _safe_rel(p["file"], "page file"),
                **({"layers": list(p["layers"])} if p.get("layers") else {}),
            }
            for p in cfg.get("page", [])
        ],
        layers=layers,
        basemap=site.get("basemap", {}),
        max_files=int(site.get("max_files", MAX_FILES)),
        max_bytes=int(site.get("max_bytes", MAX_BYTES)),
        max_layer_bytes=int(site.get("max_layer_bytes", MAX_LAYER_BYTES)),
        data=[
            DataEntry(_safe_rel(d["src"], "site.data src"), _safe_rel(d["dest"], "site.data dest"))
            for d in site.get("data", [])
        ],
    )


def budget_errors(out: Path, m: Manifest) -> list[str]:
    files = [p for p in out.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    errs = []
    if len(files) > m.max_files:
        errs.append(f"site has {len(files)} files; budget is {m.max_files} (site.max_files)")
    if total > m.max_bytes:
        errs.append(f"site is {total} bytes; budget is {m.max_bytes} (site.max_bytes)")
    return errs
