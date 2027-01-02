from __future__ import annotations

import pytest

from spatial_project.site import units
from spatial_project.site.charts import bar_chart, inline_charts

EVIL = '<script>alert("x")</script>'


def test_chart_escapes_labels_and_keys() -> None:
    svg = bar_chart(
        {
            "id": "f",
            "label": EVIL,
            "kind": "modelled",
            "unit": "count",
            "values": {EVIL: 3, "b&c": 1, "none": None},
        }
    )
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg
    assert "b&amp;c" in svg
    assert "–" in svg  # null shown as en dash


def test_inline_charts_reports_unknown_and_empty() -> None:
    html, errs = inline_charts(
        "<!-- chart:nope --><!-- chart:v -->", {"v": {"id": "v", "unit": "count", "value": 1}}
    )
    assert len(errs) == 2
    assert "<!-- chart:nope -->" in html


@pytest.mark.parametrize(
    ("value", "unit", "text"),
    [
        (None, "m2", "–"),
        (1_129_425_377, "m2", "1,130 km²"),
        (2.74476e-8, "per_m2", "2.74 per 100 km²"),
        (0.0649, "ratio", "+6.49 %"),
        (-0.5, "ratio", "-50 %"),
        (50, "count", "50"),
        (0.0, "count", "0"),
    ],
)
def test_fmt(value: float | None, unit: str, text: str) -> None:
    assert units.fmt(value, unit) == text


def test_units_json_shape() -> None:
    d = units.as_json()["display"]
    assert d["m2"]["secondary"]["label"] == "mi²"
    assert units.convert(units.M2_PER_MI2, "m2", "secondary") == (1.0, "mi²")
