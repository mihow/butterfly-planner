"""iNaturalist API v2 client: rate limited, asks only for the fields the study uses.

Practices followed (https://www.inaturalist.org/pages/api+recommended+practices):
at most one request a second and well under 10,000 a day, 200 records a page,
paging by ``id_above``. No user names or photos are requested.
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import requests

    from spatial_project.geojson import BBox

SOURCE_ID = "inaturalist"
API = "https://api.inaturalist.org/v2"
LEPIDOPTERA = 47157
BUTTERFLIES = 47224  # Papilionoidea
PER_PAGE = 200
THROTTLED = 429
THROTTLE_PAUSE_S = 60.0
MAX_THROTTLED = 8
LIFE_STAGE = 1  # controlled attribute "Life Stage"
STAGES = {2: "adult", 4: "pupa", 6: "larva", 7: "egg", 8: "juvenile", 16: "subimago"}
OBS_FIELDS = (
    "(id:!t,observed_on:!t,location:!t,positional_accuracy:!t,taxon:(id:!t,ancestor_ids:!t),"
    "annotations:(controlled_attribute_id:!t,controlled_value_id:!t))"
)
TAXON_FIELDS = "(id:!t,name:!t,rank:!t,preferred_common_name:!t,ancestor_ids:!t)"


class RateLimiter:
    """One request per ``interval`` seconds across all threads."""

    def __init__(self, interval: float = 1.5) -> None:
        self.interval = interval
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            at = max(now, self._next)
            self._next = at + self.interval
        time.sleep(max(0.0, at - now))

    def pause(self, seconds: float) -> None:
        """Hold every thread's next request for ``seconds`` (after the server throttles us)."""
        with self._lock:
            self._next = max(self._next, time.monotonic() + seconds)


def area_params(bbox: BBox, place_ids: list[int]) -> dict[str, Any]:
    """Research grade, wild by definition, coordinates not obscured."""
    w, s, e, n = bbox
    return {
        "swlng": w,
        "swlat": s,
        "nelng": e,
        "nelat": n,
        "place_id": ",".join(str(p) for p in place_ids),
        "quality_grade": "research",
        "geoprivacy": "open",
        "taxon_geoprivacy": "open",
    }


def get(
    session: requests.Session, limiter: RateLimiter, endpoint: str, params: dict[str, Any]
) -> dict[str, Any]:
    url = f"{API}/{endpoint}"
    limiter.wait()
    resp = session.get(url, params=params)
    for _ in range(MAX_THROTTLED):
        if resp.status_code != THROTTLED:
            break
        limiter.pause(THROTTLE_PAUSE_S)
        limiter.wait()
        resp = session.get(url, params=params)
    resp.raise_for_status()
    return resp.json()


def life_stage(annotations: list[dict[str, Any]] | None) -> str:
    for a in annotations or []:
        if a.get("controlled_attribute_id") == LIFE_STAGE:
            return STAGES.get(a.get("controlled_value_id") or 0, "other")
    return ""


def to_row(obs: dict[str, Any]) -> list[Any] | None:
    """``id, taxon path, date, lat, lon, accuracy_m, life stage``; None without a date or place."""
    if not obs.get("observed_on") or not obs.get("location") or not obs.get("taxon"):
        return None
    lat, lon = obs["location"].split(",")
    path = [*obs["taxon"].get("ancestor_ids", []), obs["taxon"]["id"]]
    return [
        obs["id"],
        "/".join(str(t) for t in dict.fromkeys(path)),
        obs["observed_on"],
        round(float(lat), 5),
        round(float(lon), 5),
        obs.get("positional_accuracy") or "",
        life_stage(obs.get("annotations")),
    ]
