"""A fake HTTP session that answers by URL prefix. No request leaves the machine."""

from __future__ import annotations

import io
import json
from typing import Any
from urllib.parse import urlencode

import requests


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.content = body
        self.status_code = status
        self.raw = io.BytesIO(body)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)  # type: ignore[arg-type]

    def json(self) -> Any:
        return json.loads(self.content)

    def iter_content(self, n: int):
        while chunk := self.raw.read(n):
            yield chunk

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *a: object) -> None:
        return None


Answer = bytes | dict[str, Any] | list[Any] | tuple[int, bytes]


class RouteSession:
    """``routes`` maps a URL prefix to an answer, or to a list of answers used in turn.

    Longest prefix wins. Every call is recorded as ``(method, url, params)``.
    """

    def __init__(self, routes: dict[str, Answer | list[Answer]]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self._turn: dict[str, int] = {}

    def _answer(self, url: str) -> FakeResponse:
        prefix = max((p for p in self.routes if url.startswith(p)), key=len, default=None)
        if prefix is None:
            return FakeResponse(b"no route", 404)
        ans = self.routes[prefix]
        if isinstance(ans, list) and ans and not isinstance(ans[0], int | float | str):
            i = self._turn.get(prefix, 0)
            self._turn[prefix] = i + 1
            ans = ans[min(i, len(ans) - 1)]
        if isinstance(ans, tuple):
            return FakeResponse(ans[1], ans[0])
        if isinstance(ans, dict | list):
            return FakeResponse(json.dumps(ans).encode())
        return FakeResponse(ans)

    def get(self, url: str, params: dict[str, Any] | None = None, **kw: Any) -> FakeResponse:
        self.calls.append(("GET", url, dict(params or {})))
        full = url + ("?" + urlencode(params, doseq=True) if params else "")
        return self._answer(full)

    def request(self, method: str, url: str, **kw: Any) -> FakeResponse:
        self.calls.append((method, url, {}))
        return self._answer(url)


TIFF = b"II*\x00" + b"\x00" * 60
