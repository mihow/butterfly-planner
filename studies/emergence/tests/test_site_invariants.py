"""Rules from docs/contract.md, checked on the sources and on a built site."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from spatial_project.site.build import build_site
from tests.conftest import REPO

SITE_SRC = REPO / "site_src"
PAGES = sorted(SITE_SRC.glob("*.html"))
OWN_CODE = [
    p
    for p in SITE_SRC.rglob("*")
    if p.suffix in {".html", ".js", ".css"} and "vendor" not in p.parts
]
EXTERNAL = re.compile(
    r"""(?:src|href)\s*=\s*["'](?:https?:)?//|fetch\(\s*["'](?:https?:)?//|url\(\s*["']?(?:https?:)?//"""
)
ABS_PATH = re.compile(r"""(?:src|href)\s*=\s*["']/(?!/)""")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("inv") / "site"
    build_site(REPO, out, strict=True)
    return out


@pytest.mark.parametrize("path", OWN_CODE, ids=lambda p: p.relative_to(SITE_SRC).as_posix())
def test_no_external_or_root_absolute_urls(path: Path) -> None:
    text = path.read_text()
    assert not EXTERNAL.search(text), "external URL in page code: vendor it instead"
    assert not ABS_PATH.search(text), "root-absolute URL: use relative URLs"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_skeleton(page: Path) -> None:
    html = page.read_text()
    for needle in (
        '<header id="site-header">',
        '<main id="main">',
        '<footer id="site-footer">',
        "Site.init({",
        'name="viewport"',
        'lang="en"',
    ):
        assert needle in html, needle
    plain = re.search(r'<script src="js/site\.js[^"]*"></script>', html)
    assert plain, "site.js in <head> without defer"
    css = re.findall(r'href="css/([a-z0-9_-]+)\.css', html)
    assert css[0] == "base"
    assert page.stem in css, f"page CSS must be css/{page.stem}.css"


def test_page_code_lives_in_page_folders() -> None:
    for js in (SITE_SRC / "js").rglob("*.js"):
        rel = js.relative_to(SITE_SRC / "js")
        assert rel.as_posix() == "site.js" or len(rel.parts) == 2, rel


def test_stats_are_empty_in_source() -> None:
    """Pages never contain typed numbers: stat elements are filled from figures.json."""
    for page in PAGES:
        for m in re.finditer(r'<span class="stat"[^>]*>(.*?)</span>', page.read_text()):
            assert m.group(1).strip() == "", f"{page.name}: typed value in a stat element"


def test_vendor_checksums_match_versions_md() -> None:
    table = (SITE_SRC / "vendor" / "VERSIONS.md").read_text()
    rows = re.findall(r"\| `([^`]+)` \|.*\| `([0-9a-f]{64})` \|", table)
    assert len(rows) == 3
    for rel, digest in rows:
        assert hashlib.sha256((SITE_SRC / "vendor" / rel).read_bytes()).hexdigest() == digest, rel


def test_dark_mode_tokens_cover_light_tokens() -> None:
    css = (SITE_SRC / "css" / "base.css").read_text()
    root = re.search(r":root \{(.*?)\n\}", css, re.S)
    dark = re.search(r':root\[data-theme="dark"\] \{(.*?)\n\}', css, re.S)
    assert root and dark
    colours = set(re.findall(r"(--[a-z0-9-]+):\s*#", root.group(1)))
    assert colours <= set(re.findall(r"(--[a-z0-9-]+):", dark.group(1)))
    assert ':root:not([data-theme="light"])' in css
    assert "prefers-reduced-motion" in css and "@media print" in css


def test_built_site_relative_only(built: Path) -> None:
    for p in built.rglob("*.html"):
        assert not ABS_PATH.search(p.read_text()), p.name
