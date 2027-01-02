"""The only source of unit conversion constants. Emitted as ``site/data/units.json``.

The ETL writes raw SI values plus a unit name; ``Site.fmt`` (site.js) and
``charts.py`` convert for display using ``DISPLAY``.
"""

from __future__ import annotations

from typing import Any

M2_PER_KM2 = 1_000_000.0
M2_PER_HA = 10_000.0
M2_PER_MI2 = 2_589_988.110336
M2_PER_ACRE = 4_046.8564224
M_PER_KM = 1_000.0
M_PER_MI = 1_609.344
M_PER_FT = 0.3048
M_PER_IN = 0.0254
M3_PER_ACRE_FT = 1_233.481_837_547_52

#: unit -> primary and optional secondary display: label and the factor that
#: multiplies the SI value.
DISPLAY: dict[str, dict[str, Any]] = {
    "m2": {
        "primary": {"label": "km²", "factor": 1 / M2_PER_KM2},
        "secondary": {"label": "mi²", "factor": 1 / M2_PER_MI2},
    },
    "per_m2": {
        "primary": {"label": "per 100 km²", "factor": 100 * M2_PER_KM2},
        "secondary": {"label": "per 100 mi²", "factor": 100 * M2_PER_MI2},
    },
    "m": {
        "primary": {"label": "km", "factor": 1 / M_PER_KM},
        "secondary": {"label": "mi", "factor": 1 / M_PER_MI},
    },
    "m_elev": {
        "primary": {"label": "m", "factor": 1.0},
        "secondary": {"label": "ft", "factor": 1 / M_PER_FT},
    },
    "days": {"primary": {"label": "days", "factor": 1.0}},
    "count": {"primary": {"label": "", "factor": 1.0}},
    "ratio": {"primary": {"label": "%", "factor": 100.0, "signed": True}},
    "fraction": {"primary": {"label": "%", "factor": 100.0}},
    "m_depth": {
        "primary": {"label": "m", "factor": 1.0},
        "secondary": {"label": "ft", "factor": 1 / M_PER_FT},
    },
    "m_rain": {
        "primary": {"label": "mm", "factor": 1_000.0},
        "secondary": {"label": "in", "factor": 1 / M_PER_IN},
    },
    "m3": {
        "primary": {"label": "m³", "factor": 1.0},
        "secondary": {"label": "acre-ft", "factor": 1 / M3_PER_ACRE_FT},
    },
}


def convert(value: float, unit: str, which: str = "primary") -> tuple[float, str]:
    spec = DISPLAY[unit][which]
    return value * spec["factor"], spec["label"]


def sig(value: float, digits: int = 3) -> str:
    """``value`` to ``digits`` significant figures with thousands separators."""
    if value == 0:
        return "0"
    rounded = float(f"{value:.{digits}g}")
    if rounded.is_integer():
        return f"{int(rounded):,}"
    return f"{rounded:,.{max(0, digits - 1 - int(f'{abs(rounded):e}'.split('e')[1]))}f}"


def fmt(value: float | None, unit: str) -> str:
    """Primary display string, e.g. ``2.74 per 100 km²``. None -> en dash."""
    if value is None:
        return "–"
    shown, label = convert(value, unit)
    spec = DISPLAY[unit]["primary"]
    text = sig(shown)
    if spec.get("signed") and shown > 0:
        text = "+" + text
    if not label:
        return text
    return f"{text} {label}" if label == "%" else f"{text} {label}"


def as_json() -> dict[str, Any]:
    return {"display": DISPLAY}
