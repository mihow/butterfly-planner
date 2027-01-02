"""The site validator. Standard library only; runs inside ``build-site``.

Errors fail every build. Warnings fail only ``--strict`` builds.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Any

from spatial_project.geojson import iter_coords

if TYPE_CHECKING:
    from pathlib import Path

KINDS = ("measured", "modelled", "estimated")
_INIT_SOURCES = re.compile(r"Site\.init\(\s*\{[^}]*?sources\s*:\s*\[([^\]]*)\]", re.S)
_INIT_ANY = re.compile(r"Site\.init\(")
_QUOTED = re.compile(r"""['"]([^'"]+)['"]""")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def ok(self, strict: bool = False) -> bool:
        return not self.errors and not (strict and self.warnings)

    def extend(self, other: Report) -> None:
        self.errors += other.errors
        self.warnings += other.warnings

    def text(self) -> str:
        lines = [f"error: {e}" for e in self.errors] + [f"warning: {w}" for w in self.warnings]
        return "\n".join(lines)


# ---------------------------------------------------------------- figures


def check_figures(
    figures: list[dict[str, Any]], source_ids: set[str], method_ids: set[str]
) -> Report:
    r = Report()
    seen: set[str] = set()
    for i, fig in enumerate(figures):
        fid = fig.get("id") or f"#{i}"
        if fid in seen:
            r.errors.append(f"figure {fid}: duplicate id")
        seen.add(fid)
        kind = fig.get("kind")
        if kind not in KINDS:
            r.errors.append(f"figure {fid}: unknown kind {kind!r} (use one of {', '.join(KINDS)})")
        if kind in ("modelled", "estimated") and not fig.get("method_id"):
            r.errors.append(f"figure {fid}: {kind} figure has no method_id")
        mid = fig.get("method_id")
        if mid and mid not in method_ids:
            r.errors.append(f"figure {fid}: method_id {mid!r} is not in sources.toml")
        sids = fig.get("source_ids") or []
        if not sids:
            r.errors.append(f"figure {fid}: no source_ids")
        r.errors += [
            f"figure {fid}: source_id {s!r} is not in sources.toml"
            for s in sids
            if s not in source_ids
        ]
        if not fig.get("unit"):
            r.errors.append(f"figure {fid}: no unit")
        if ("value" in fig) == ("values" in fig):
            r.errors.append(f"figure {fid}: needs exactly one of value or values")
    ids = {f.get("id") for f in figures}
    for fig in figures:
        r.errors += [
            f"figure {fig.get('id')}: from {d!r} is not a figure"
            for d in fig.get("from", [])
            if d not in ids
        ]
    return r


# ---------------------------------------------------------------- pages


class _StatScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stats: list[tuple[int, str | None]] = []
        self.figrefs: list[tuple[int, str]] = []
        self.landmarks: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        line = self.getpos()[0]
        classes = (a.get("class") or "").split()
        if "stat" in classes:
            self.stats.append((line, a.get("data-fig")))
        if a.get("data-fig"):
            self.figrefs.append((line, a["data-fig"] or ""))
        if (tag, a.get("id")) in (
            ("header", "site-header"),
            ("main", "main"),
            ("footer", "site-footer"),
        ):
            self.landmarks.add(tag)


def page_sources(html: str) -> list[str] | None:
    """The ``sources`` array passed to ``Site.init``, or None when there is no call."""
    m = _INIT_SOURCES.search(html)
    if m:
        return _QUOTED.findall(m.group(1))
    return [] if _INIT_ANY.search(html) else None


def check_page(name: str, html: str, figure_ids: set[str], source_ids: set[str]) -> Report:
    r = Report()
    scan = _StatScanner()
    scan.feed(html)
    for line, fig in scan.stats:
        if not fig:
            r.errors.append(f"{name}:{line}: class=stat element has no data-fig")
    for line, fig in scan.figrefs:
        if fig not in figure_ids:
            r.errors.append(f"{name}:{line}: data-fig {fig!r} is not in figures.json")
    missing = {"header", "main", "footer"} - scan.landmarks
    if missing:
        r.errors.append(f"{name}: missing landmark(s) {sorted(missing)} (see docs/contract.md)")
    sources = page_sources(html)
    if sources is None:
        r.errors.append(f"{name}: no Site.init({{page, sources}}) call")
    else:
        if not sources:
            r.warnings.append(f"{name}: Site.init lists no sources")
        r.errors += [
            f"{name}: source {s!r} is not in sources.toml" for s in sources if s not in source_ids
        ]
    return r


# ---------------------------------------------------------------- layers and GeoJSON


def _has_nonfinite(obj: Any) -> bool:
    if isinstance(obj, float):
        return not math.isfinite(obj)
    if isinstance(obj, dict):
        return any(_has_nonfinite(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_nonfinite(v) for v in obj)
    return False


def _reject(name: str) -> float:
    raise ValueError(f"{name} is not valid JSON")


def check_geojson(
    name: str,
    path: Path,
    bbox: tuple[float, float, float, float],
    max_bytes: int,
    pad: float = 0.01,
) -> Report:
    r = Report()
    size = path.stat().st_size
    if size > max_bytes:
        r.errors.append(f"{name}: {size} bytes exceeds the layer budget of {max_bytes}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject)
    except ValueError as exc:
        r.errors.append(f"{name}: invalid JSON or NaN ({exc})")
        return r
    if _has_nonfinite(doc):
        r.errors.append(f"{name}: contains NaN or Infinity")
    if doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
        r.errors.append(f"{name}: not a GeoJSON FeatureCollection")
        return r
    if not doc["features"]:
        r.warnings.append(f"{name}: no features")
    w, s, e, n = bbox
    outside = 0
    for i, feat in enumerate(doc["features"]):
        geom = feat.get("geometry") if isinstance(feat, dict) else None
        if not isinstance(geom, dict) or "type" not in geom:
            r.errors.append(f"{name}: feature {i} has no geometry")
            continue
        try:
            pts = list(iter_coords(geom))
        except (TypeError, IndexError):
            r.errors.append(f"{name}: feature {i} has malformed coordinates")
            continue
        if any(not (w - pad <= x <= e + pad and s - pad <= y <= n + pad) for x, y in pts):
            outside += 1
    if outside:
        r.errors.append(f"{name}: {outside} feature(s) fall outside the AOI bbox {bbox}")
    return r


def check_layers(
    layers: list[dict[str, Any]],
    data_dir: Path,
    source_ids: set[str],
    bbox: tuple[float, float, float, float],
    max_layer_bytes: int,
    method_ids: set[str] | None = None,
) -> Report:
    r = Report()
    for layer in layers:
        lid = layer.get("id", "?")
        kind, mid = layer.get("kind"), layer.get("method")
        if kind is not None and kind not in KINDS:
            r.errors.append(f"layer {lid}: unknown kind {kind!r} (use one of {', '.join(KINDS)})")
        if kind in ("modelled", "estimated") and not mid:
            r.errors.append(f"layer {lid}: {kind} layer has no method")
        if mid and method_ids is not None and mid not in method_ids:
            r.errors.append(f"layer {lid}: method {mid!r} is not in sources.toml")
        sources = layer.get("sources") or []
        if not sources:
            r.errors.append(f"layer {lid}: lists no sources")
        r.errors += [
            f"layer {lid}: source {s!r} is not in sources.toml"
            for s in sources
            if s not in source_ids
        ]
        path = data_dir / layer.get("file", "")
        if not path.is_file():
            r.errors.append(
                f"layer {lid}: {layer.get('file')} not found under data/ (run make etl)"
            )
            continue
        r.extend(
            check_geojson(f"layer {lid}", path, bbox, layer.get("max_bytes") or max_layer_bytes)
        )
    return r


# ---------------------------------------------------------------- entry point


def validate(
    site_dir: Path,
    *,
    source_ids: set[str],
    method_ids: set[str],
    layers: list[dict[str, Any]],
    bbox: tuple[float, float, float, float],
    max_layer_bytes: int,
) -> Report:
    """Validate a built site directory: figures, pages, layers and every GeoJSON file."""
    r = Report()
    data_dir = site_dir / "data"
    fig_path = data_dir / "figures.json"
    figures: list[dict[str, Any]] = []
    if fig_path.is_file():
        figures = json.loads(fig_path.read_text(encoding="utf-8")).get("figures", [])
        r.extend(check_figures(figures, source_ids, method_ids))
    else:
        r.warnings.append("data/figures.json not found")
    figure_ids = {str(f.get("id")) for f in figures}
    for page in sorted(site_dir.glob("*.html")):
        r.extend(check_page(page.name, page.read_text(encoding="utf-8"), figure_ids, source_ids))
    r.extend(check_layers(layers, data_dir, source_ids, bbox, max_layer_bytes, method_ids))
    layer_files = {data_dir / layer.get("file", "") for layer in layers}
    for gj in sorted(data_dir.rglob("*.geojson")):
        if gj not in layer_files:
            rel = gj.relative_to(site_dir).as_posix()
            r.extend(check_geojson(rel, gj, bbox, max_layer_bytes))
    return r
