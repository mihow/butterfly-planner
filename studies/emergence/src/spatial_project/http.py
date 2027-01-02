"""Shared HTTP session with retry, backoff and a default timeout.

Datasource clients take a ``session`` argument and default to :func:`create_session`,
so tests pass a fake and no request ever leaves the machine.
"""

from __future__ import annotations

import os
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEFAULT_TIMEOUT = 30.0
#: Identifies the client to public services (Overpass asks for this). Set
#: SPATIAL_USER_AGENT to name your project. Keep it plain: the AZGEO ArcGIS Hub
#: answered 404 to an agent string carrying a "(+https://github.com/)" suffix
#: and 200 to this one (2026-11-15); some county and federal sites also refuse
#: an agent naming python-requests.
USER_AGENT = os.environ.get("SPATIAL_USER_AGENT", "spatial-project/0.1")


def default_retry() -> Retry:
    """4 retries with exponential backoff (0, 2, 4, 8 s) on throttling and gateway errors."""
    return Retry(
        total=4,
        backoff_factor=2,
        status_forcelist=[429, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
        raise_on_status=False,
    )


class TimeoutSession(requests.Session):
    """A ``requests.Session`` that applies ``timeout`` when the caller gives none."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT) -> None:
        super().__init__()
        self.timeout = timeout

    def request(self, *args: Any, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        return super().request(*args, **kwargs)


def create_session(
    retry: Retry | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    user_agent: str = USER_AGENT,
) -> TimeoutSession:
    """Build a session with the retry adapter mounted for http and https."""
    session = TimeoutSession(timeout=timeout)
    adapter = HTTPAdapter(max_retries=retry or default_retry())
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers["User-Agent"] = user_agent
    return session
