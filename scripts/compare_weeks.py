"""One-off trip-planning report: compare candidate weeks at a site.

Pulls past years' daily weather (Open-Meteo archive) and iNaturalist
research-grade butterfly records for fixed day-of-year windows, and prints a
plain-text comparison. Standard library only, so it runs without installing
the package.

Usage: python scripts/compare_weeks.py
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

UA = {"User-Agent": "butterfly-planner-ci"}
LAT, LON = 44.46, -121.64  # Camp Sherman, Oregon
FIRST_YEAR, LAST_YEAR = 2012, 2026
# (label, start (month, day), number of days)
WINDOWS: list[tuple[str, tuple[int, int], int]] = [
    ("Jun 13-19", (6, 13), 7),
    ("Jun 20-26", (6, 20), 7),
    ("Jun 27-Jul 3", (6, 27), 7),
    ("Jul 1-5", (7, 1), 5),
    ("Jul 4-10", (7, 4), 7),
    ("Jul 8-12", (7, 8), 5),
    ("Jul 11-17", (7, 11), 7),
    ("Jul 18-24", (7, 18), 7),
]
BOXES: dict[str, dict[str, float]] = {
    "basin floor (Camp Sherman, Jack Creek, Preserve)": {
        "swlat": 44.40,
        "swlng": -121.72,
        "nelat": 44.56,
        "nelng": -121.55,
    },
    "wider Metolius (incl. Canyon Creek Meadows, Green Ridge)": {
        "swlat": 44.35,
        "swlng": -121.85,
        "nelat": 44.65,
        "nelng": -121.50,
    },
}
BUTTERFLIES = 47224  # Papilionoidea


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


def window_days(start: tuple[int, int], n: int) -> list[tuple[int, int]]:
    d0 = date(2027, *start)
    return [((d0 + timedelta(i)).month, (d0 + timedelta(i)).day) for i in range(n)]


def weather() -> None:
    data = get(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": LAT,
            "longitude": LON,
            "start_date": f"{FIRST_YEAR}-01-01",
            "end_date": f"{LAST_YEAR}-07-31",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,sunshine_duration",
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch",
            "timezone": "America/Los_Angeles",
        },
    )
    print(
        f"WEATHER: Open-Meteo archive, grid elevation {data.get('elevation')} m, "
        f"{FIRST_YEAR}-{LAST_YEAR}"
    )
    d = data["daily"]
    rows: dict[str, tuple[float, float, float, float]] = {}
    for t, hi, lo, pr, sun in zip(
        d["time"],
        d["temperature_2m_max"],
        d["temperature_2m_min"],
        d["precipitation_sum"],
        d["sunshine_duration"],
        strict=True,
    ):
        if hi is None or lo is None:
            continue
        rows[t] = (hi, lo, pr or 0.0, (sun or 0.0) / 3600)
    # cumulative growing degree days, base 50F cap 86F, from Jan 1
    gdd: dict[str, float] = {}
    years = range(FIRST_YEAR, LAST_YEAR + 1)
    for y in years:
        total, day = 0.0, date(y, 1, 1)
        while day <= date(y, 7, 31):
            k = day.isoformat()
            if k in rows:
                hi = min(max(rows[k][0], 50), 86)
                lo = min(max(rows[k][1], 50), 86)
                total += (hi + lo) / 2 - 50
            gdd[k] = total
            day += timedelta(1)
    print(
        "window | high | low | rain days | sun h | >=90F | <65F | good days | "
        "GDD at midpoint (min-max)"
    )
    for label, start, n in WINDOWS:
        days = window_days(start, n)
        keys = [f"{y}-{m:02d}-{dd:02d}" for y in years for m, dd in days]
        v = [rows[k] for k in keys if k in rows]
        cnt = len(v)
        mid = days[n // 2]
        g = [gdd[f"{y}-{mid[0]:02d}-{mid[1]:02d}"] for y in years]
        good = sum(1 for x in v if x[3] > 3 and x[0] >= 60 and x[2] < 0.1)
        print(
            " | ".join(
                [
                    label,
                    f"{sum(x[0] for x in v) / cnt:.0f}F",
                    f"{sum(x[1] for x in v) / cnt:.0f}F",
                    f"{100 * sum(1 for x in v if x[2] >= 0.04) / cnt:.0f}%",
                    f"{sum(x[3] for x in v) / cnt:.1f}",
                    f"{100 * sum(1 for x in v if x[0] >= 90) / cnt:.0f}%",
                    f"{100 * sum(1 for x in v if x[0] < 65) / cnt:.0f}%",
                    f"{100 * good / cnt:.0f}%",
                    f"{sum(g) / len(g):.0f} ({min(g):.0f}-{max(g):.0f})",
                ]
            )
        )
    print("\nPer-year detail (recent years):")
    for y in range(2017, LAST_YEAR + 1):
        a = [rows[f"{y}-07-{dd:02d}"] for dd in range(1, 6)]
        b = [rows[f"{y}-07-{dd:02d}"] for dd in range(8, 13)]
        print(
            f"  {y}: Jul 1-5 highs {[round(x[0]) for x in a]} "
            f"lows {[round(x[1]) for x in a]} rain {sum(x[2] for x in a):.2f}in | "
            f"Jul 8-12 highs {[round(x[0]) for x in b]} "
            f"lows {[round(x[1]) for x in b]} rain {sum(x[2] for x in b):.2f}in | "
            f"GDD Jun20 {gdd[f'{y}-06-20']:.0f} Jul1 {gdd[f'{y}-07-01']:.0f} "
            f"Jul10 {gdd[f'{y}-07-10']:.0f}"
        )


def inat() -> None:
    api = "https://api.inaturalist.org/v1/observations"
    for name, box in BOXES.items():
        print(f"\nINATURALIST research-grade butterflies, all years: {name}")
        print(
            "window | butterfly obs | obs per day | species | all-taxa obs | "
            "butterfly share | top species"
        )
        for label, start, n in WINDOWS:
            by_month: dict[int, list[int]] = {}
            for m, dd in window_days(start, n):
                by_month.setdefault(m, []).append(dd)
            obs = alltaxa = 0
            species: dict[str, int] = {}
            for m, dds in by_month.items():
                q = {**box, "month": m, "day": ",".join(map(str, dds))}
                bq = {**q, "taxon_id": BUTTERFLIES, "quality_grade": "research"}
                sc = get(f"{api}/species_counts", {**bq, "per_page": 500})
                for r in sc["results"]:
                    nm = r["taxon"].get("preferred_common_name") or r["taxon"]["name"]
                    species[nm] = species.get(nm, 0) + r["count"]
                time.sleep(1)
                obs += get(api, {**bq, "per_page": 0})["total_results"]
                time.sleep(1)
                alltaxa += get(api, {**q, "verifiable": "true", "per_page": 0})["total_results"]
                time.sleep(1)
            top = sorted(species.items(), key=lambda kv: -kv[1])[:8]
            share = f"{100 * obs / alltaxa:.0f}%" if alltaxa else "n/a"
            print(
                f"{label} | {obs} | {obs / n:.1f} | {len(species)} | {alltaxa} | {share} | "
                + ", ".join(f"{k} {c}" for k, c in top)
            )
        hist = get(
            f"{api}/histogram",
            {
                **box,
                "taxon_id": BUTTERFLIES,
                "quality_grade": "research",
                "interval": "week_of_year",
                "date_field": "observed",
            },
        )
        wk = hist["results"]["week_of_year"]
        print(
            "by week of year (weeks 18-36): "
            + ", ".join(f"w{k}:{wk.get(str(k), 0)}" for k in range(18, 37))
        )
        time.sleep(1)


if __name__ == "__main__":
    weather()
    inat()
