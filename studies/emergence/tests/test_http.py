from __future__ import annotations

import contextlib
from typing import Any

from spatial_project.http import DEFAULT_TIMEOUT, create_session, default_retry


def test_retry_policy() -> None:
    r = default_retry()
    assert r.total == 4
    assert r.backoff_factor == 2
    assert set(r.status_forcelist or []) == {429, 502, 503, 504}
    assert set(r.allowed_methods or []) == {"GET", "HEAD"}


def test_session_mounts_retry_and_user_agent() -> None:
    s = create_session()
    adapter: Any = s.get_adapter("https://example.invalid/")
    assert adapter.max_retries.total == 4
    assert "spatial-project" in s.headers["User-Agent"]


def test_default_timeout_applied(monkeypatch: Any) -> None:
    s = create_session(timeout=7)
    seen: dict[str, Any] = {}

    def fake_send(request: Any, **kwargs: Any) -> Any:
        seen.update(kwargs)
        raise RuntimeError("stop")

    monkeypatch.setattr(s, "send", fake_send)
    for call in (
        lambda: s.get("https://example.invalid/"),
        lambda: s.get("https://example.invalid/", timeout=3),
    ):
        with contextlib.suppress(RuntimeError):
            call()
        assert seen["timeout"] in (7, 3)
    assert DEFAULT_TIMEOUT == 30.0
