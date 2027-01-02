"""Build the Hamilton driver and run it in-process."""

from __future__ import annotations

from typing import Any

from hamilton import driver

from spatial_project.config import Settings
from spatial_project.pipeline import layers, outputs, raw
from spatial_project.provenance.models import Registry


def build_driver() -> driver.Driver:
    return driver.Builder().with_modules(raw, layers, outputs).build()


def output_nodes(dr: driver.Driver) -> list[str]:
    """Every ``write_*`` node: the default targets of ``make etl``."""
    return sorted(v.name for v in dr.list_available_variables() if v.name.startswith("write_"))


def run(
    settings: Settings,
    registry: Registry,
    nodes: list[str] | None = None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dr = build_driver()
    return dr.execute(
        list(nodes or output_nodes(dr)),
        inputs={"settings": settings, "registry": registry},
        overrides=overrides or {},
    )
