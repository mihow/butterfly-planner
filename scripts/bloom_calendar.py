"""One-off trip-planning report: wildflower bloom and butterfly timing by site.

For each site, prints iNaturalist research-grade records by week of year for
(a) flowering plants annotated as "Flowering" and (b) butterflies, the weeks
in which each is at least half of its peak, and the top flowering species by
month. Standard library only.

Usage: python scripts/bloom_calendar.py
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

UA = {"User-Agent": "butterfly-planner-ci"}
API = "https://api.inaturalist.org/v1/observations"
BUTTERFLIES = 47224  # Papilionoidea
FLOWERING_PLANTS = 47125  # Angiospermae
FLOWERING = {"term_id": 12, "term_value_id": 13}  # Plant Phenology = Flowering
WEEKS = range(9, 38)
MONTHS = range(3, 9)
# name: (swlat, swlng, nelat, nelng)
SITES: dict[str, tuple[float, float, float, float]] = {
    "East Gorge (Rowena, Memaloose, Catherine Creek, Lyle)": (45.62, -121.45, 45.77, -121.22),
    "Columbia Hills / Deschutes River mouth": (45.58, -121.22, 45.76, -120.85),
    "Klickitat River": (45.77, -121.30, 45.98, -121.00),
    "Lower Deschutes (Maupin, White River, Tygh)": (45.05, -121.30, 45.32, -120.95),
    "Dog Mountain": (45.69, -121.73, 45.73, -121.68),
    "Baskett Slough / mid Willamette Valley": (44.90, -123.34, 45.03, -123.18),
    "Estacada / Milo McIver": (45.24, -122.46, 45.36, -122.28),
    "Clackamas River corridor (Fish Creek to Ripplebrook)": (45.02, -122.35, 45.25, -122.00),
    "Hood east foothills (Rock Creek Res., Eightmile)": (45.18, -121.50, 45.45, -121.30),
    "Smith Rock / Crooked River": (44.28, -121.25, 44.45, -121.02),
    "Metolius basin floor": (44.40, -121.72, 44.56, -121.55),
    "Big Summit Prairie (Ochocos)": (44.30, -120.32, 44.44, -120.08),
    "Cascade Head": (45.03, -124.02, 45.08, -123.95),
    "Mount Hebo": (45.19, -123.80, 45.24, -123.70),
    "Saddle Mountain": (45.95, -123.71, 45.99, -123.65),
    "Marys Peak": (44.48, -123.60, 44.53, -123.52),
    "Silver Star Mountain": (45.72, -122.27, 45.78, -122.20),
    "Iron Mountain / Cone Peak": (44.38, -122.18, 44.43, -122.10),
    "Lookout Mountain / High Prairie (Hood east)": (45.32, -121.56, 45.37, -121.50),
    "Mount Hood meadows (Elk Meadows to Timberline)": (45.30, -121.75, 45.40, -121.60),
    "Canyon Creek Meadows (Three Fingered Jack)": (44.46, -121.86, 44.52, -121.76),
    "Bird Creek Meadows (Mount Adams)": (46.12, -121.47, 46.18, -121.38),
}


def get(url: str, params: dict[str, object]) -> dict:
    full = url + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            req = urllib.request.Request(full, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as exc:
            print(f"  retry {attempt + 1}: {exc}")
            time.sleep(10 * (attempt + 1))
    raise SystemExit(f"failed: {full}")


def week_start(week: int) -> str:
    d = date(2027, 1, 1) + timedelta(days=7 * (week - 1))
    return f"{d:%b} {d.day}"


def weekly(box: dict[str, float], extra: dict[str, object]) -> dict[int, int]:
    res = get(
        f"{API}/histogram",
        {
            **box,
            **extra,
            "quality_grade": "research",
            "interval": "week_of_year",
            "date_field": "observed",
        },
    )
    wk = res["results"]["week_of_year"]
    time.sleep(1.1)
    return {w: int(wk.get(str(w), 0)) for w in WEEKS}


def smooth(counts: dict[int, int]) -> dict[int, float]:
    return {
        w: (counts.get(w - 1, counts[w]) + counts[w] + counts.get(w + 1, counts[w])) / 3
        for w in counts
    }


def window(counts: dict[int, int]) -> str:
    total = sum(counts.values())
    if total < 15:
        return f"too few records ({total})"
    s = smooth(counts)
    peak = max(s, key=lambda w: s[w])
    lo = hi = peak
    while lo - 1 in s and s[lo - 1] >= 0.5 * s[peak]:
        lo -= 1
    while hi + 1 in s and s[hi + 1] >= 0.5 * s[peak]:
        hi += 1
    return (
        f"peak week of {week_start(peak)}; at least half of peak from "
        f"{week_start(lo)} to {week_start(hi + 1)} ({total} records)"
    )


if __name__ == "__main__":
    for name, (swlat, swlng, nelat, nelng) in SITES.items():
        box = {"swlat": swlat, "swlng": swlng, "nelat": nelat, "nelng": nelng}
        fl = weekly(box, {"taxon_id": FLOWERING_PLANTS, **FLOWERING})
        bf = weekly(box, {"taxon_id": BUTTERFLIES})
        print(f"\n== {name}")
        print(f"bloom: {window(fl)}")
        print(f"butterflies: {window(bf)}")
        print("week starting | flowering obs | butterfly obs")
        print(" ".join(f"{week_start(w)}:{fl[w]}/{bf[w]}" for w in WEEKS))
        for m in MONTHS:
            sc = get(
                f"{API}/species_counts",
                {
                    **box,
                    **FLOWERING,
                    "taxon_id": FLOWERING_PLANTS,
                    "quality_grade": "research",
                    "month": m,
                    "per_page": 8,
                },
            )
            top = ", ".join(
                f"{r['taxon'].get('preferred_common_name') or r['taxon']['name']} {r['count']}"
                for r in sc["results"]
            )
            print(f"  month {m}: {sc['total_results']} flowering spp | {top}")
            time.sleep(1.1)
