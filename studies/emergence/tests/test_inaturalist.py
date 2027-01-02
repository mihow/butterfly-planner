"""The observation client and the resumable, paged fetch."""

from __future__ import annotations

import csv
import gzip
import itertools
from typing import Any

from spatial_project.config import Settings
from spatial_project.datasources.inaturalist import client, fetch
from spatial_project.provenance.models import Registry
from tests.fakes import RouteSession


def obs(i: int, **kw: Any) -> dict[str, Any]:
    return {
        "id": i,
        "observed_on": "2024-06-01",
        "location": "45.1234567,-121.5",
        "positional_accuracy": 10,
        "taxon": {"id": 7, "ancestor_ids": [1, 5, 7]},
        "annotations": [],
        **kw,
    }


class Api:
    """Answers /observations from a list, honouring id_above, id_below and per_page."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any]) -> Any:
        self.calls.append(params)
        rows = [
            r
            for r in self.rows
            if params.get("id_above", 0) < r["id"] < params.get("id_below", 1e12)
        ]
        rows.sort(key=lambda r: r["id"], reverse=params.get("order") == "desc")

        class R:
            status_code = 200

            def raise_for_status(self) -> None: ...

            def json(self) -> dict[str, Any]:
                return {"results": rows[: params["per_page"]], "total_results": len(rows)}

        return R()


def test_to_row_and_life_stage() -> None:
    larva = {"controlled_attribute_id": 1, "controlled_value_id": 6}
    assert client.to_row(obs(3, annotations=[larva])) == [
        3, "1/5/7", "2024-06-01", 45.12346, -121.5, 10, "larva",
    ]  # fmt: skip
    assert client.to_row(obs(3, observed_on=None)) is None
    assert client.to_row(obs(3, location=None)) is None
    assert client.life_stage([{"controlled_attribute_id": 9, "controlled_value_id": 2}]) == ""


def test_id_ranges_cover_every_id_once() -> None:
    ranges = fetch.id_ranges(1003, 10)
    assert ranges[0][0] == 0 and ranges[-1][1] == 1003
    assert all(a[1] == b[0] for a, b in itertools.pairwise(ranges))


def test_fetch_pages_and_is_complete(
    settings_tmp: Settings, registry: Registry, monkeypatch: Any
) -> None:
    monkeypatch.setattr(client.RateLimiter, "wait", lambda self: None)
    monkeypatch.setattr(client, "PER_PAGE", 7)
    api = Api([obs(i) for i in range(1, 1201, 3)])
    path = fetch.fetch_observations(settings_tmp, registry, session=api)
    rows = list(csv.DictReader(gzip.decompress(path.read_bytes()).decode().splitlines()))
    assert [int(r["id"]) for r in rows] == list(range(1, 1201, 3))
    assert not (path.parent / "parts").exists()
    n = len(api.calls)
    assert fetch.fetch_observations(settings_tmp, registry, session=api) == path
    assert len(api.calls) == n, "a fresh file is not fetched again"


def test_fetch_resumes(settings_tmp: Settings, registry: Registry, monkeypatch: Any) -> None:
    monkeypatch.setattr(client.RateLimiter, "wait", lambda self: None)
    parts = settings_tmp.raw_dir / "inaturalist" / "parts"
    parts.mkdir(parents=True)
    (parts / "plan.json").write_text('{"max_id": 600}')
    (parts / "0.json").write_text("[]")  # ids 1-10 were fetched already, with no records
    api = Api([obs(i) for i in range(1, 700)])
    path = fetch.fetch_observations(settings_tmp, registry, session=api)
    rows = list(csv.DictReader(gzip.decompress(path.read_bytes()).decode().splitlines()))
    assert [int(r["id"]) for r in rows] == list(range(11, 601))


def test_rate_limiter_spaces_requests(monkeypatch: Any) -> None:
    waits: list[float] = []
    monkeypatch.setattr(client.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(client.time, "sleep", waits.append)
    limiter = client.RateLimiter(1.05)
    for _ in range(3):
        limiter.wait()
    assert [round(w, 2) for w in waits] == [0.0, 1.05, 2.1]


def test_throttling_pauses_then_retries(monkeypatch: Any) -> None:
    limiter = client.RateLimiter(0)
    pauses: list[float] = []
    monkeypatch.setattr(limiter, "pause", pauses.append)
    session = RouteSession({client.API: [(429, b"{}"), (200, b'{"results": []}')]})
    assert client.get(session, limiter, "observations", {}) == {"results": []}  # type: ignore[arg-type]
    assert pauses == [client.THROTTLE_PAUSE_S]
