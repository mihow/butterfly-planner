"""Shared fixtures. Tests never touch the network or the repo's data/ tree."""

from __future__ import annotations

from pathlib import Path

import pytest

from spatial_project.config import Settings, load_settings
from spatial_project.provenance.models import Registry

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings_tmp(tmp_path: Path) -> Settings:
    """The repo's project.toml with data/ redirected to a temp dir."""
    return load_settings(REPO, data_dir=tmp_path / "data")


@pytest.fixture
def registry() -> Registry:
    return Registry.load(REPO / "sources.toml")
