from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from spatial_project import store


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.raw = io.BytesIO(body)
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, n: int):
        while chunk := self.raw.read(n):
            yield chunk

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *a: object) -> None:
        return None


class FakeSession:
    def __init__(self, body: bytes = b"a,b\n1,2\n", status: int = 200) -> None:
        self.body, self.status, self.calls = body, status, []

    def get(self, url: str, **kw: object) -> FakeResponse:
        self.calls.append(url)
        return FakeResponse(self.body, self.status)


def test_file_url_fetch_writes_sidecar(tmp_path: Path) -> None:
    (tmp_path / "src.csv").write_text("x\n1\n")
    dest = tmp_path / "raw" / "s" / "src.csv"
    out = store.fetch("s1", "file:src.csv", dest, root=tmp_path)
    assert out.read_text() == "x\n1\n"
    meta = store.read_sidecar(dest)
    assert meta is not None
    assert meta.source_id == "s1"
    assert meta.bytes == 4
    assert meta.sha256 == store.sha256_file(dest)


def test_fetch_once_without_ttl(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one")
    dest = tmp_path / "raw" / "a.txt"
    store.fetch("a", "file:a.txt", dest, root=tmp_path)
    (tmp_path / "a.txt").write_text("two")
    store.fetch("a", "file:a.txt", dest, root=tmp_path)
    assert dest.read_text() == "one"
    store.fetch("a", "file:a.txt", dest, root=tmp_path, force=True)
    assert dest.read_text() == "two"


def test_is_fresh_honours_ttl(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x")
    dest = tmp_path / "raw" / "a.txt"
    then = datetime(2024, 1, 1, tzinfo=UTC)
    store.fetch("a", "file:a.txt", dest, root=tmp_path, now=then)
    assert store.is_fresh(dest, 2, now=then + timedelta(days=1))
    assert not store.is_fresh(dest, 2, now=then + timedelta(days=3))
    assert store.is_fresh(dest, None)
    assert not store.is_fresh(tmp_path / "missing", None)
    store.sidecar_path(dest).unlink()
    assert not store.is_fresh(dest, None)


def test_http_fetch_uses_session_and_params(tmp_path: Path) -> None:
    sess = FakeSession()
    dest = tmp_path / "raw" / "x.csv"
    store.fetch(
        "x",
        "https://example.invalid/data?a=1",
        dest,
        root=tmp_path,
        params={"b": "2"},
        session=sess,
    )  # type: ignore[arg-type]
    assert sess.calls == ["https://example.invalid/data?a=1&b=2"]
    assert dest.read_bytes() == b"a,b\n1,2\n"
    assert store.read_sidecar(dest).params == {"b": "2"}  # type: ignore[union-attr]
    assert not dest.with_name("x.csv.part").exists()


def test_http_error_raises(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        store.fetch(
            "x",
            "https://example.invalid/",
            tmp_path / "x",
            root=tmp_path,
            session=FakeSession(status=500),
        )  # type: ignore[arg-type]


def test_bad_scheme_and_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="scheme"):
        store.fetch("x", "ftp://host/x", tmp_path / "x", root=tmp_path)
    with pytest.raises(FileNotFoundError):
        store.fetch("x", "file:nope.csv", tmp_path / "x", root=tmp_path)


def test_file_url_forms(tmp_path: Path) -> None:
    assert store.resolve_file_url("file:a/b.csv", tmp_path) == tmp_path / "a/b.csv"
    assert store.resolve_file_url("file:///abs/b.csv", tmp_path) == Path("/abs/b.csv")
    assert store.with_params("u", None) == "u"


def test_retrieved_dates_latest_wins(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x")
    raw = tmp_path / "raw"
    store.fetch(
        "s", "file:a.txt", raw / "1.txt", root=tmp_path, now=datetime(2024, 1, 1, tzinfo=UTC)
    )
    store.fetch(
        "s", "file:a.txt", raw / "2.txt", root=tmp_path, now=datetime(2024, 3, 1, tzinfo=UTC)
    )
    (raw / "junk.txt.meta.json").write_text("{not json")
    assert store.retrieved_dates(raw) == {"s": "2024-03-01"}


def test_dumps_refuses_nan() -> None:
    with pytest.raises(ValueError):
        store.dumps({"a": float("nan")})
    assert store.dumps({"a": 1}) == '{"a":1}'


def test_write_records_licence_and_attribution(tmp_path: Path) -> None:
    dest = tmp_path / "raw" / "a.json"
    store.write(
        "a", "https://x/q", dest, b"{}", params={"k": 1}, license="ODbL 1.0", attribution="© OSM"
    )
    meta = store.read_sidecar(dest)
    assert meta is not None
    assert (meta.license, meta.attribution, meta.bytes) == ("ODbL 1.0", "© OSM", 2)
    assert store.is_fresh(dest, None, params={"k": 1})
    assert not store.is_fresh(dest, None, params={"k": 2})
