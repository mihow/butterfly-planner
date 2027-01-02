"""One-off trip-planning report: compare candidate sites by half-month.

For each site, prints past years' weather (Open-Meteo archive) and
iNaturalist research-grade butterfly records for half-month windows from
March through June. Standard library only.

Usage: python scripts/compare_sites.py
"""

from __future__ import annotations

import calendar
import json
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "butterfly-planner-ci"}
FIRST_YEAR, LAST_YEAR = 2012, 2026
MONTHS = (3, 4, 5, 6)
BUTTERFLIES = 47224  # Papilionoidea
# name: (weather lat, weather lon, swlat, swlng, nelat, nelng)
SITES: dict[str, tuple[float, float, float, float, float, float]] = {
    "Clackamas River corridor (Fish Creek to Ripplebrook)": (
        45.12, -122.10, 45.02, -122.35, 45.25, -122.00),
    "Estacada / Milo McIver": (45.30, -122.38, 45.24, -122.46, 45.36, -122.28),
    "Sandy River / Oxbow": (45.50, -122.29, 45.45, -122.34, 45.56, -122.18),
    "East Gorge (Rowena, Memaloose, Catherine Creek, Lyle)": (
        45.69, -121.35, 45.62, -121.45, 45.77, -121.22),
    "Columbia Hills / Deschutes River mouth": (
        45.65, -121.05, 45.58, -121.22, 45.76, -120.85),
    "Klickitat River": (45.82, -121.15, 45.77, -121.30, 45.98, -121.00),
    "Lower Deschutes (Maupin, White River, Tygh)": (
        45.17, -121.08, 45.05, -121.30, 45.32, -120.95),
    "Hood east foothills (Rock Creek Res., Eightmile)": (
        45.30, -121.40, 45.18, -121.50, 45.45, -121.30),
    "Cottonwood Canyon (John Day River)": (
        45.48, -120.47, 45.38, -120.60, 45.58, -120.35),
    "Baskett Slough / mid Willamette Valley": (
        44.96, -123.26, 44.90, -123.34, 45.03, -123.18),
    "Silver Falls": (44.87, -122.65, 44.82, -122.72, 44.93, -122.56),
    "Smith Rock / Crooked River": (44.37, -121.14, 44.28, -121.25, 44.45, -121.02),
    "Metolius basin floor": (44.46, -121.64, 44.40, -121.72, 44.56, -121.55),
}


def get(url: str, params: dict[str, object]) -> dict:
    full = url + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            req = urllib.request.Request(full, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as exc:
            print(f"  retry {attempt + 1}: {exc}")
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"failed: {full}")


def halves() -> list[tuple[str, int, list[int]]]:
    out = []
    for m in MONTHS:
        last = calendar.monthrange(2027, m)[1]
        name = calendar.month_abbr[m]
        out.append((f"{name} 1-15", m, list(range(1, 16))))
        out.append((f"{name} 16-{last}", m, list(range(16, last + 1))))
    return out


def weather(lat: float, lon: float) -> dict[str, str]:
    data = get(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": lat,
            "longitude": lon,
            "start_date": f"{FIRST_YEAR}-03-01",
            "end_date": f"{LAST_YEAR}-06-30",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,sunshine_duration",
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch",
            "timezone": "America/Los_Angeles",
        },
    )
    d = data["daily"]
    out: dict[str, str] = {"elev": f"{data.get('elevation', 0) * 3.281:.0f} ft"}
    for label, m, days in halves():
        v = [
            (hi, lo, pr or 0.0, (sun or 0.0) / 3600)
            for t, hi, lo, pr, sun in zip(
                d["time"],
                d["temperature_2m_max"],
                d["temperature_2m_min"],
                d["precipitation_sum"],
                d["sunshine_duration"],
                strict=True,
            )
            if hi is not None
            and lo is not None
            and int(t[5:7]) == m
            and int(t[8:10]) in days
        ]
        n = len(v)
        good = sum(1 for x in v if x[3] > 3 and x[0] >= 60 and x[2] < 0.1)
        out[label] = (
            f"{sum(x[0] for x in v) / n:.0f}/{sum(x[1] for x in v) / n:.0f}F "
            f"rain {100 * sum(1 for x in v if x[2] >= 0.04) / n:.0f}% "
            f"good {100 * good / n:.0f}%"
        )
    return out


def butterflies(box: tuple[float, float, float, float]) -> dict[str, str]:
    out: dict[str, str] = {}
    for label, m, days in halves():
        sc = get(
            "https://api.inaturalist.org/v1/observations/species_counts",
            {
                "swlat": box[0],
                "swlng": box[1],
                "nelat": box[2],
                "nelng": box[3],
                "month": m,
                "day": ",".join(map(str, days)),
                "taxon_id": BUTTERFLIES,
                "quality_grade": "research",
                "per_page": 500,
            },
        )
        res = sc["results"]
        top = ", ".join(
            f"{r['taxon'].get('preferred_common_name') or r['taxon']['name']} {r['count']}"
            for r in res[:6]
        )
        out[label] = f"{len(res)} spp, {sum(r['count'] for r in res)} obs | {top}"
        time.sleep(1)
    return out


if __name__ == "__main__":
    for name, (lat, lon, *box) in SITES.items():
        w = weather(lat, lon)
        b = butterflies((box[0], box[1], box[2], box[3]))
        print(f"\n== {name} (weather grid {w['elev']})")
        for label, _, _ in halves():
            print(f"{label:>10} | {w[label]} | {b[label]}")
