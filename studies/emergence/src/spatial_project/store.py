"""The raw tier: fetched files in their native format plus a ``.meta.json`` sidecar.

``fetch`` is the only way data enters ``data/raw/``. It handles ``http(s)://`` URLs
and ``file:`` URLs (relative to the project root), so a vendored sample takes the
same path as a download. Freshness is explicit: a file is fresh when its sidecar
exists and it is younger than ``ttl_days``; ``ttl_days=None`` means fetch once.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from pydantic import BaseModel, Field

from spatial_project.http import create_session

if TYPE_CHECKING:
    import requests

SIDECAR_SUFFIX = ".meta.json"
CHUNK = 1 << 16


class Sidecar(BaseModel):
    source_id: str
    url: str
    fetched_at: datetime
    sha256: str
    bytes: int
    params: dict[str, Any] = Field(default_factory=dict)
    # The licence and credit line the data was fetched under (e.g. ODbL for OSM),
    # copied from the registry so a raw file carries its terms with it.
    license: str | None = None
    attribution: str | None = None


def sidecar_path(path: Path) -> Path:
    return path.with_name(path.name + SIDECAR_SUFFIX)


def read_sidecar(path: Path) -> Sidecar | None:
    meta = sidecar_path(path)
    if not meta.is_file():
        return None
    return Sidecar.model_validate_json(meta.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def is_fresh(
    path: Path,
    ttl_days: float | None,
    now: datetime | None = None,
    params: dict[str, Any] | None = None,
) -> bool:
    """True when ``path`` and its sidecar exist and the fetch is younger than ``ttl_days``.

    With ``params``, the sidecar must also record the same request parameters, so a
    changed AOI or option fetches again.
    """
    if not path.is_file():
        return False
    meta = read_sidecar(path)
    if meta is None:
        return False
    if params is not None and json.loads(dumps(meta.params)) != json.loads(dumps(params)):
        return False
    if ttl_days is None:
        return True
    now = now or datetime.now(UTC)
    return now - meta.fetched_at < timedelta(days=ttl_days)


def with_params(url: str, params: dict[str, Any] | None) -> str:
    if not params:
        return url
    return url + ("&" if "?" in url else "?") + urlencode(params, doseq=True)


def resolve_file_url(url: str, root: Path) -> Path:
    """``file:examples/x.csv`` -> ``<root>/examples/x.csv``; ``file:///abs`` stays absolute."""
    rest = url.removeprefix("file:")
    if rest.startswith("//"):
        rest = rest[2:]
    p = Path(rest)
    return p if p.is_absolute() else root / p


def fetch(
    source_id: str,
    url: str,
    dest: Path,
    *,
    root: Path,
    ttl_days: float | None = None,
    params: dict[str, Any] | None = None,
    session: requests.Session | None = None,
    force: bool = False,
    now: datetime | None = None,
    license: str | None = None,
    attribution: str | None = None,
) -> Path:
    """Fetch ``url`` to ``dest`` unless it is fresh, and write the sidecar."""
    if not force and is_fresh(dest, ttl_days, now=now, params=params or {}):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    full_url = with_params(url, params)
    if url.startswith("file:"):
        src = resolve_file_url(url, root)
        if not src.is_file():
            raise FileNotFoundError(f"{source_id}: {src} does not exist")
        shutil.copyfile(src, tmp)
    elif url.startswith(("http://", "https://")):
        if session is None:
            session = create_session()
        with session.get(full_url, stream=True) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as f:
                for block in resp.iter_content(CHUNK):
                    f.write(block)
    else:
        raise ValueError(f"{source_id}: unsupported URL scheme in {url!r}")
    tmp.replace(dest)
    _write_sidecar(
        dest, source_id, full_url, params, now=now, license=license, attribution=attribution
    )
    return dest


def write(
    source_id: str,
    url: str,
    dest: Path,
    data: bytes,
    *,
    params: dict[str, Any] | None = None,
    now: datetime | None = None,
    license: str | None = None,
    attribution: str | None = None,
) -> Path:
    """Write ``data`` (assembled from one or more requests to ``url``) with a sidecar.

    For fetches that ``fetch`` cannot do in one GET, such as paged ArcGIS queries.
    Check freshness first with ``is_fresh(dest, ttl_days)``.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    _write_sidecar(dest, source_id, url, params, now=now, license=license, attribution=attribution)
    return dest


def _write_sidecar(
    dest: Path,
    source_id: str,
    url: str,
    params: dict[str, Any] | None,
    *,
    now: datetime | None,
    license: str | None,
    attribution: str | None,
) -> None:
    meta = Sidecar(
        source_id=source_id,
        url=url,
        fetched_at=now or datetime.now(UTC),
        sha256=sha256_file(dest),
        bytes=dest.stat().st_size,
        params=params or {},
        license=license,
        attribution=attribution,
    )
    sidecar_path(dest).write_text(meta.model_dump_json(indent=2) + "\n", encoding="utf-8")


def retrieved_dates(raw_dir: Path) -> dict[str, str]:
    """``{source_id: YYYY-MM-DD}`` from every sidecar under ``raw_dir`` (latest wins)."""
    out: dict[str, str] = {}
    for meta in sorted(raw_dir.rglob("*" + SIDECAR_SUFFIX)):
        try:
            side = Sidecar.model_validate_json(meta.read_text(encoding="utf-8"))
        except ValueError:
            continue
        day = side.fetched_at.date().isoformat()
        if day > out.get(side.source_id, ""):
            out[side.source_id] = day
    return out


def dumps(obj: Any) -> str:
    """Stable, minified JSON that refuses NaN and Infinity."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
