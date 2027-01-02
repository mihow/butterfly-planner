"""Build ``site/`` from ``site_src/`` and ``data/processed/site/``. Standard library only.

Steps: copy ``site_src/`` (minus ``*.md``, pages not in ``[[page]]`` with their code,
and vendor folders no page uses), copy processed data to ``site/data/``
(JSON minified, NaN rejected), write ``layers.json``, ``units.json``, ``site.json``,
substitute ``{{BUILD_DATE}}``, ``{{GIT_SHA}}`` and ``{{ASSET_V}}`` in HTML, inline
charts, validate provenance, check the budget, then write ``build.json``.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html import escape
from typing import TYPE_CHECKING, Any

from spatial_project.provenance.validate import Report, page_sources, validate
from spatial_project.site import units
from spatial_project.site.charts import inline_charts
from spatial_project.site.manifest import Manifest, budget_errors, load_manifest

if TYPE_CHECKING:
    from pathlib import Path

EXCLUDE_SUFFIXES = {".md"}
IGNORED_NAMES = {".DS_Store", "Thumbs.db", "__pycache__"}
JSON_SUFFIXES = {".json", ".geojson"}
BUILD_MARKER = "build.json"


class BuildError(RuntimeError):
    pass


@dataclass
class BuildResult:
    out: Path
    files: int = 0
    bytes: int = 0
    git_sha: str = "unknown"
    git_dirty: bool = False
    report: Report = field(default_factory=Report)

    def summary(self) -> str:
        lines = [
            f"built {self.out}: {self.files} files, {self.bytes / 1e6:.2f} MB, git {self.git_sha}"
            + (" (dirty)" if self.git_dirty else "")
        ]
        lines += [f"warning: {w}" for w in self.report.warnings]
        return "\n".join(lines)


def _reject_constant(name: str) -> Any:
    raise ValueError(f"{name} is not allowed in JSON (use null)")


def minify_json(src: Path) -> bytes:
    obj = json.loads(src.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def git_info(root: Path) -> tuple[str, bool]:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()

    try:
        sha = git("rev-parse", "--short=12", "HEAD")
        dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    except (OSError, subprocess.CalledProcessError):
        return "unknown", False
    return sha, dirty


def build_date() -> str:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    when = datetime.fromtimestamp(int(epoch), UTC) if epoch else datetime.now(UTC)
    return when.date().isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _prepare_out(out: Path) -> None:
    if out.exists():
        if any(out.iterdir()) and not (out / "data" / BUILD_MARKER).is_file():
            raise BuildError(
                f"{out} exists and is not a previous site build; refusing to delete it"
            )
        shutil.rmtree(out)
    out.mkdir(parents=True)


def _copy_tree(src_root: Path, dest_root: Path, *, minify: bool) -> list[Path]:
    written: list[Path] = []
    for src in sorted(src_root.rglob("*")):
        rel = src.relative_to(src_root)
        if src.is_dir() or any(part in IGNORED_NAMES for part in rel.parts):
            continue
        if not minify and src.suffix in EXCLUDE_SUFFIXES:
            continue
        dest = dest_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if minify and src.suffix in JSON_SUFFIXES:
            try:
                dest.write_bytes(minify_json(src))
            except ValueError as exc:
                raise BuildError(f"{src}: {exc}") from exc
        else:
            shutil.copyfile(src, dest)
        written.append(dest)
    return written


def _prune_unlisted(out: Path, m: Manifest) -> list[str]:
    """Drop optional pages that ``[[page]]`` does not list, and vendor folders no page uses.

    A page ``<stem>.html`` brings ``js/<stem>/`` and ``css/<stem>.css``; a folder
    ``vendor/<name>/`` stays only if a published page references ``vendor/<name>/``.
    So a project that does not list the 3D page publishes none of its code or three.js.
    """
    listed = {p["file"] for p in m.pages}
    dropped: list[str] = []
    for page in sorted(out.glob("*.html")):
        if page.name in listed:
            continue
        page.unlink()
        shutil.rmtree(out / "js" / page.stem, ignore_errors=True)
        (out / "css" / f"{page.stem}.css").unlink(missing_ok=True)
        dropped.append(page.name)
    html = "".join(p.read_text(encoding="utf-8") for p in out.glob("*.html"))
    vendor = out / "vendor"
    for lib in sorted(vendor.iterdir()) if vendor.is_dir() else []:
        if lib.is_dir() and f"vendor/{lib.name}/" not in html:
            shutil.rmtree(lib)
            dropped.append(f"vendor/{lib.name}/")
    return dropped


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _registry_ids(root: Path) -> tuple[set[str], set[str]]:
    path = root / "sources.toml"
    if not path.is_file():
        return set(), set()
    with path.open("rb") as f:
        reg = tomllib.load(f)
    return {s["id"] for s in reg.get("source", [])}, {m["id"] for m in reg.get("method", [])}


def _asset_version(out: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.suffix in {".js", ".css"}:
            h.update(p.relative_to(out).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


def _render_pages(
    out: Path, tokens: dict[str, str], figures: dict[str, dict[str, Any]]
) -> list[str]:
    errors: list[str] = []
    for page in sorted(out.rglob("*.html")):
        html = page.read_text(encoding="utf-8")
        for key, value in tokens.items():
            html = html.replace("{{" + key + "}}", escape(value))
        html, errs = inline_charts(html, figures)
        errors += [f"{page.relative_to(out).as_posix()}: {e}" for e in errs]
        page.write_text(html, encoding="utf-8")
    return errors


def _write_generated(out: Path, m: Manifest, sha: str, date: str) -> None:
    data = out / "data"
    _write_json(data / "layers.json", {"layers": m.layers})
    _write_json(data / "units.json", units.as_json())
    _write_json(
        data / "site.json",
        {
            "name": m.name,
            "title": m.title,
            "bbox": list(m.bbox),
            "pages": m.pages,
            "basemap": m.basemap if m.basemap.get("url") else None,
            "imagery": "data/imagery/epochs.json"
            if (data / "imagery" / "epochs.json").is_file()
            else None,
            "scenarios": "data/scenarios.json" if (data / "scenarios.json").is_file() else None,
            "build_date": date,
            "git_sha": sha,
        },
    )


def _write_build_json(out: Path, sha: str, dirty: bool, date: str) -> tuple[int, int]:
    files = []
    for p in sorted(out.rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            files.append(
                {
                    "path": p.relative_to(out).as_posix(),
                    "bytes": len(data),
                    "sha256": sha256_bytes(data),
                }
            )
    total = sum(int(f["bytes"]) for f in files)
    _write_json(
        out / "data" / BUILD_MARKER,
        {
            "build_date": date,
            "git_sha": sha,
            "git_dirty": dirty,
            "total_files": len(files) + 1,
            "total_bytes": total,
            "files": files,
        },
    )
    built = out / "data" / BUILD_MARKER
    return len(files) + 1, total + built.stat().st_size


def _used_sources(out: Path, m: Manifest, figures: dict[str, dict[str, Any]]) -> set[str]:
    """Source ids named by a layer, a figure or a page's ``Site.init``."""
    used = {s for layer in m.layers for s in layer.get("sources") or []}
    used |= {s for f in figures.values() for s in f.get("source_ids") or []}
    for page in out.glob("*.html"):
        used |= set(page_sources(page.read_text(encoding="utf-8")) or [])
    return used


def build_site(root: Path, out: Path | None = None, *, strict: bool = False) -> BuildResult:
    """Build the site. Raises ``BuildError`` on validation errors (and warnings if strict)."""
    out = out or root / "site"
    site_src = root / "site_src"
    processed = root / "data" / "processed"
    if (site_src / "data").exists():
        raise BuildError("site_src/data/ must not exist: data comes from data/processed/site/")
    try:
        m = load_manifest(root)
    except (KeyError, ValueError, OSError) as exc:
        raise BuildError(f"project.toml: {exc}") from exc
    sha, dirty = git_info(root)
    date = build_date()
    result = BuildResult(out=out, git_sha=sha, git_dirty=dirty)

    _prepare_out(out)
    _copy_tree(site_src, out, minify=False)
    _prune_unlisted(out, m)
    if (processed / "site").is_dir():
        _copy_tree(processed / "site", out / "data", minify=True)
    for entry in m.data:
        src = processed / entry.src
        if not src.is_file():
            raise BuildError(f"[[site.data]] {entry.src} not found under data/processed/")
        dest = out / "data" / entry.dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(minify_json(src) if src.suffix in JSON_SUFFIXES else src.read_bytes())
    _write_generated(out, m, sha, date)

    fig_path = out / "data" / "figures.json"
    figures = (
        {f["id"]: f for f in json.loads(fig_path.read_text(encoding="utf-8")).get("figures", [])}
        if fig_path.is_file()
        else {}
    )
    tokens = {"BUILD_DATE": date, "GIT_SHA": sha, "ASSET_V": _asset_version(out)}
    chart_errors = _render_pages(out, tokens, figures)

    source_ids, method_ids = _registry_ids(root)
    report = validate(
        out,
        source_ids=source_ids,
        method_ids=method_ids,
        layers=m.layers,
        bbox=m.bbox,
        max_layer_bytes=m.max_layer_bytes,
    )
    report.errors = chart_errors + report.errors
    published = out / "data" / "sources.json"
    if published.is_file():
        rows = json.loads(published.read_text(encoding="utf-8"))["sources"]
        listed = {s["id"] for s in rows}
        if listed != source_ids:
            report.warnings.append(
                "data/sources.json is out of date with sources.toml (run make etl)"
            )
        used = _used_sources(out, m, figures)
        report.warnings += [
            f"source {s['id']}: no retrieved date in data/sources.json (run make etl)"
            for s in rows
            if s["id"] in used and not s.get("retrieved")
        ]
        report.warnings += [
            f"source {s['id']}: file: url without upstream_url (say where the copy came from)"
            for s in rows
            if str(s.get("url", "")).startswith("file:")
            and not s.get("upstream_url")
            and s.get("origin") != "project"
        ]
    else:
        report.warnings.append("data/sources.json not found (run make etl)")
    result.files, result.bytes = _write_build_json(out, sha, dirty, date)
    report.errors += budget_errors(out, m)
    result.report = report
    if not report.ok(strict=strict):
        raise BuildError(report.text())
    return result


def serve(directory: Path, port: int = 8000, host: str = "127.0.0.1") -> None:  # pragma: no cover
    """Serve ``directory`` over http (``fetch`` does not work on ``file://``)."""
    if not (directory / "index.html").is_file():
        raise SystemExit(f"{directory} has no index.html; run make build-site first")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
        print(f"serving {directory} at http://{host}:{port}/ (Ctrl-C to stop)")
        with contextlib.suppress(KeyboardInterrupt):
            httpd.serve_forever()
