"""The built site in a browser at phone and desktop widths, non-local requests blocked."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest

pytestmark = pytest.mark.e2e
sync_api = pytest.importorskip("playwright.sync_api")

VIEWPORTS = {"390": {"width": 390, "height": 844}, "1280": {"width": 1280, "height": 900}}
LIT = "() => { const m = Site.maps.index; let n = 0; for (let h = 0; h < Emergence.data.meta.hexes; h++) if ((m.getFeatureState({source: 'hexes', id: h}).o || 0) > 0) n++; return n; }"


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with sync_api.sync_playwright() as p:
        # CHROMIUM_PATH: use a browser that is already installed
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        yield b
        b.close()


@pytest.fixture
def open_page(browser: Any, site_url: str) -> Iterator[Any]:
    pages = []

    def _open(
        name: str = "index.html", vp: str = "1280", scheme: str = "light", motion: str = "reduce"
    ) -> Any:
        ctx = browser.new_context(
            viewport=VIEWPORTS[vp], color_scheme=scheme, reduced_motion=motion
        )
        page = ctx.new_page()
        problems: list[str] = []
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: problems.append(str(e)))

        def route(r: Any) -> None:
            if r.request.url.startswith(site_url):
                r.continue_()
            else:
                problems.append("external: " + r.request.url)
                r.abort()

        page.route("**/*", route)
        page.goto(site_url + name)
        ready = "map" if name == "index.html" else "site"
        page.wait_for_selector(f"html[data-{ready}-ready='1']", timeout=30_000)
        pages.append((ctx, problems))
        return page

    yield _open
    for ctx, problems in pages:
        ctx.close()
        assert problems == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("vp", VIEWPORTS)
@pytest.mark.parametrize("name", ["index.html", "sources.html"])
def test_page_loads_clean(open_page: Any, name: str, vp: str, scheme: str) -> None:
    page = open_page(name, vp, scheme)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    stats = page.locator(".stat").all_inner_texts()
    assert all(s.strip() and not s.startswith("–") for s in stats), "unfilled stat"


def test_plays_and_pauses(open_page: Any) -> None:
    page = open_page(motion="no-preference")
    assert page.locator("#play").inner_text() == "Pause", "starts by itself"
    a = page.evaluate("Emergence.state.day")
    page.wait_for_timeout(600)
    assert page.evaluate("Emergence.state.day") > a
    page.locator("#play").click()
    b = page.evaluate("Emergence.state.day")
    page.wait_for_timeout(200)
    assert page.evaluate("Emergence.state.day") == b
    assert open_page().locator("#play").inner_text() == "Play", "still under reduced motion"


def test_date_slider_and_views(open_page: Any) -> None:
    page = open_page()
    page.locator("#day").fill("183")
    assert page.locator("#date-big").inner_text() == "Jul 1"
    assert page.evaluate(LIT) == 0, "sightings view shows no hexagons"
    page.locator("input[value='first']").check(force=True)
    summer = page.evaluate(LIT)
    page.locator("#day").fill("60")
    assert 0 <= page.evaluate(LIT) < summer, "hexagons appear as the year goes on"
    page.locator("#all-dates").check()
    assert page.evaluate(LIT) >= summer
    page.locator("input[value='activity']").check(force=True)
    assert page.evaluate(LIT) > 0


def test_species_search_and_place(open_page: Any) -> None:
    page = open_page()
    page.locator("#species-input").fill("western tiger")
    page.locator("#species-list li").first.click()
    assert "Papilio rutulus" in page.locator("#legend").inner_text()
    page.locator("#species-clear").click()
    page.locator("#day").fill("190")
    xy = page.evaluate(
        "() => { const m = Site.maps.index, p = m.project([-122.67, 45.52]),"
        " r = m.getCanvas().getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; }"
    )
    page.mouse.click(*xy)
    assert "Around Portland" in page.locator("#place").inner_text()
    assert page.locator("#place li").count() > 5
    page.locator("#place li button").first.click()
    assert page.evaluate("Emergence.state.species !== null")


def test_dots_are_drawn(open_page: Any) -> None:
    page = open_page()

    def shot(day: int) -> bytes:
        page.evaluate(f"Emergence.show({day})")
        page.wait_for_timeout(300)
        return page.locator("#map canvas").screenshot()

    assert shot(190) != shot(20)
