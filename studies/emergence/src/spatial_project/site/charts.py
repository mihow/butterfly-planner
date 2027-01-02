"""Build-time SVG charts, inlined at ``<!-- chart:<figure_id> -->`` markers.

Colours come from CSS classes (``chart-bar`` etc. in ``base.css``) so charts follow
the theme. Every label is escaped with ``html.escape``.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any

from spatial_project.site.units import fmt

MARKER = re.compile(r"<!--\s*chart:([A-Za-z0-9_\-]+)\s*-->")
ROW = 40
LABEL_W = 150
VALUE_W = 200
WIDTH = 600


def bar_chart(figure: dict[str, Any]) -> str:
    """Horizontal bar chart of a figure's ``values`` (sorted by value, descending)."""
    values = figure.get("values")
    if not isinstance(values, dict) or not values:
        raise ValueError(f"chart {figure.get('id')}: figure has no values")
    unit = str(figure["unit"])
    items = sorted(values.items(), key=lambda kv: (-(kv[1] or 0), kv[0]))
    vmax = max((v or 0) for _, v in items) or 1.0
    bar_w = WIDTH - LABEL_W - VALUE_W
    height = ROW * len(items) + 10
    fid = escape(str(figure["id"]))
    label = escape(str(figure.get("label", fid)))
    kind = escape(str(figure.get("kind", "")))
    rows: list[str] = []
    for i, (key, val) in enumerate(items):
        y = 5 + i * ROW
        w = max(1.0, bar_w * val / vmax) if val else 0.0
        rows.append(
            f'<g class="chart-row"><title>{escape(key)}: {escape(fmt(val, unit))}</title>'
            f'<text class="chart-label" x="{LABEL_W - 8}" y="{y + 26}" text-anchor="end">{escape(key)}</text>'
            f'<rect class="chart-bar" x="{LABEL_W}" y="{y + 4}" width="{w:.1f}" height="{ROW - 10}" rx="2"/>'
            f'<text class="chart-value" x="{LABEL_W + w + 6:.1f}" y="{y + 26}">{escape(fmt(val, unit))}</text></g>'
        )
    return (
        f'<figure class="chart" data-chart="{fid}">'
        f'<svg viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{label}" '
        f'preserveAspectRatio="xMinYMin meet">{"".join(rows)}</svg>'
        f'<figcaption>{label} <span class="badge" data-kind="{kind}">{kind}</span></figcaption>'
        "</figure>"
    )


def inline_charts(html: str, figures: dict[str, dict[str, Any]]) -> tuple[str, list[str]]:
    """Replace every chart marker. Returns the new HTML and a list of errors."""
    errors: list[str] = []

    def sub(m: re.Match[str]) -> str:
        fig = figures.get(m.group(1))
        if fig is None:
            errors.append(f"chart marker names unknown figure {m.group(1)!r}")
            return m.group(0)
        try:
            return bar_chart(fig)
        except (ValueError, KeyError) as exc:
            errors.append(str(exc))
            return m.group(0)

    return MARKER.sub(sub, html), errors
