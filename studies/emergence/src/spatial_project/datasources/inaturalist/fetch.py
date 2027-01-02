"""Fetch observations and taxa into ``data/raw/inaturalist/`` (gzipped CSV + sidecar).

About 1,400 requests, one every 1.5 seconds, so roughly 35 minutes. Observation ids are
split into ranges fetched by a few threads behind one rate limiter; each finished
range is kept in ``parts/``, so an interrupted run resumes.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

from urllib3.util.retry import Retry

from spatial_project import store
from spatial_project.datasources.inaturalist import client
from spatial_project.http import create_session

if TYPE_CHECKING:
    from pathlib import Path

    from spatial_project.config import Settings
    from spatial_project.provenance.models import Registry

COLUMNS = ["id", "taxon_path", "observed_on", "lat", "lon", "accuracy_m", "life_stage"]
ID_RANGES = 60
WORKERS = 2


def id_ranges(max_id: int, n: int = ID_RANGES) -> list[tuple[int, int]]:
    """``n`` contiguous ``(above, up to and including)`` ranges covering 1..max_id."""
    step = -(-max_id // n)
    return [(i * step, min((i + 1) * step, max_id)) for i in range(n) if i * step < max_id]


def _retry() -> Retry:
    """Retry gateway errors only: ``client.get`` handles throttling, with a long pause."""
    return Retry(
        total=4, backoff_factor=2, status_forcelist=[500, 502, 503, 504], raise_on_status=False
    )


def _fetch_range(
    session: Any, limiter: client.RateLimiter, base: dict[str, Any], rng: tuple[int, int]
) -> list[list[Any]]:
    above, upto = rng
    rows: list[list[Any]] = []
    while True:
        page = client.get(
            session,
            limiter,
            "observations",
            {
                **base,
                "fields": client.OBS_FIELDS,
                "per_page": client.PER_PAGE,
                "order_by": "id",
                "order": "asc",
                "id_above": above,
                "id_below": upto + 1,
            },
        )["results"]
        rows += [r for o in page if (r := client.to_row(o)) is not None]
        if len(page) < client.PER_PAGE:
            return rows
        above = page[-1]["id"]


def fetch_observations(settings: Settings, registry: Registry, *, session: Any = None) -> Path:
    src = registry.source(client.SOURCE_ID)
    params = {
        **client.area_params(settings.bbox, settings.inaturalist.place_ids),
        "taxon_id": client.LEPIDOPTERA,
    }
    folder = settings.raw_dir / "inaturalist"
    dest = folder / "observations.csv.gz"
    if store.is_fresh(dest, src.ttl_days, params=params):
        return dest
    session = session or create_session(retry=_retry(), timeout=90)
    limiter = client.RateLimiter(settings.inaturalist.interval_s)
    newest = client.get(
        session,
        limiter,
        "observations",
        {**params, "per_page": 1, "order_by": "id", "order": "desc", "fields": "(id:!t)"},
    )["results"]
    parts = folder / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    plan = parts / "plan.json"
    if plan.is_file():  # resume with the same ranges
        max_id = json.loads(plan.read_text())["max_id"]
    else:
        max_id = newest[0]["id"]
        plan.write_text(json.dumps({"max_id": max_id}))

    def one(rng: tuple[int, int]) -> list[list[Any]]:
        part = parts / f"{rng[0]}.json"
        if part.is_file():
            return json.loads(part.read_text())
        rows = _fetch_range(session, limiter, params, rng)
        part.write_text(json.dumps(rows))
        print(f"  observations to id {rng[1]}: {len(rows)}", flush=True)
        return rows

    with ThreadPoolExecutor(WORKERS) as pool:
        chunks = list(pool.map(one, id_ranges(max_id)))
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(r for rows in chunks for r in rows)
    out = store.write(
        src.id,
        f"{client.API}/observations",
        dest,
        gzip.compress(buf.getvalue().encode(), mtime=0),
        params=params,
        license=src.license,
        attribution=src.attribution,
    )
    for p in parts.iterdir():
        p.unlink()
    parts.rmdir()
    return out


def fetch_taxa(settings: Settings, registry: Registry, *, session: Any = None) -> Path:
    """Species recorded in the area (with names) and the families of Lepidoptera."""
    src = registry.source(client.SOURCE_ID)
    params = {
        **client.area_params(settings.bbox, settings.inaturalist.place_ids),
        "taxon_id": client.LEPIDOPTERA,
    }
    dest = settings.raw_dir / "inaturalist" / "taxa.json"
    if store.is_fresh(dest, src.ttl_days, params=params):
        return dest
    session = session or create_session(retry=_retry(), timeout=90)
    limiter = client.RateLimiter(settings.inaturalist.interval_s)

    def paged(endpoint: str, extra: dict[str, Any], per_page: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        page = 1
        while True:
            doc = client.get(
                session, limiter, endpoint, {**extra, "per_page": per_page, "page": page}
            )
            out += doc["results"]
            if not doc["results"] or len(out) >= doc["total_results"]:
                return out
            page += 1

    species = paged(
        "observations/species_counts", {**params, "fields": f"(taxon:{client.TAXON_FIELDS})"}, 500
    )
    families = paged(
        "taxa",
        {"taxon_id": client.LEPIDOPTERA, "rank": "family", "fields": client.TAXON_FIELDS},
        200,
    )
    doc = {"species": [s["taxon"] for s in species], "families": families}
    return store.write(
        src.id,
        f"{client.API}/observations/species_counts",
        dest,
        store.dumps(doc).encode(),
        params=params,
        license=src.license,
        attribution=src.attribution,
    )
