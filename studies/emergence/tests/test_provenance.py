from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from spatial_project.provenance.models import Figure, Registry
from spatial_project.provenance.validate import (
    check_figures,
    check_geojson,
    check_layers,
    check_page,
    page_sources,
)

SRC = {"s1", "s2"}
METH = {"m1"}


def fig(**kw: object) -> dict[str, object]:
    base = {
        "id": "f",
        "label": "F",
        "value": 1,
        "unit": "count",
        "kind": "measured",
        "source_ids": ["s1"],
    }
    base.update(kw)
    return base


def test_figure_model_rules() -> None:
    Figure.model_validate(fig())
    with pytest.raises(ValidationError):
        Figure.model_validate(fig(kind="guessed"))
    with pytest.raises(ValidationError, match="method_id"):
        Figure.model_validate(fig(kind="modelled"))
    with pytest.raises(ValidationError, match="exactly one"):
        Figure.model_validate(fig(values={"a": 1}))
    with pytest.raises(ValidationError, match="values_kind"):
        Figure.model_validate({**fig(values={"a": 1}), "value": None})
    f = Figure.model_validate({**fig(kind="estimated", method_id="m1"), "from": ["g"]})
    assert f.to_json()["from"] == ["g"]
    assert isinstance(Figure.model_validate(fig(value=5)).value, int)


def test_registry(tmp_path: Path, registry: Registry) -> None:
    assert registry.source("natural_earth").publisher
    assert registry.method("adult_filter").code.startswith("src/")
    with pytest.raises(KeyError):
        registry.source("nope")
    with pytest.raises(KeyError):
        registry.method("nope")
    p = tmp_path / "s.toml"
    p.write_text(
        '[[source]]\nid="a"\nname="n"\npublisher="p"\nurl="u"\nlicense="l"\nused_for="x"\n' * 2
    )
    with pytest.raises(ValidationError, match="duplicate"):
        Registry.load(p)


def test_check_figures() -> None:
    assert check_figures([fig()], SRC, METH).errors == []
    errs = check_figures(
        [
            fig(id="a", kind="weird"),
            fig(id="b", kind="modelled"),
            fig(id="c", source_ids=["zz"]),
            fig(id="d", kind="estimated", method_id="m9"),
            fig(id="e", source_ids=[], unit=""),
            {**fig(id="g"), "values": {}},
            {**fig(id="a"), "from": ["missing"]},
        ],
        SRC,
        METH,
    ).errors
    text = "\n".join(errs)
    for needle in (
        "unknown kind",
        "no method_id",
        "'zz'",
        "'m9'",
        "no source_ids",
        "no unit",
        "exactly one",
        "duplicate",
        "'missing'",
    ):
        assert needle in text


PAGE = """<header id="site-header"></header><main id="main">
<span class="stat" data-fig="f"></span>
<span class="stat"></span>
<span data-fig="ghost"></span>
</main><footer id="site-footer"></footer>
<script>Site.init({ page: 'x', sources: ['s1', "bad"] });</script>"""


def test_check_page() -> None:
    r = check_page("p.html", PAGE, {"f"}, SRC)
    text = "\n".join(r.errors)
    assert "p.html:3: class=stat element has no data-fig" in text
    assert "'ghost'" in text
    assert "'bad'" in text
    r2 = check_page("q.html", "<main id=main></main>", set(), SRC)
    assert any("landmark" in e for e in r2.errors)
    assert any("Site.init" in e for e in r2.errors)
    r3 = check_page("r.html", PAGE.replace("sources: ['s1', \"bad\"]", "x: 1"), {"f", "ghost"}, SRC)
    assert r3.warnings


def test_page_sources() -> None:
    assert page_sources("Site.init({page:'a', sources:['x','y']})") == ["x", "y"]
    assert page_sources("Site.init({page:'a'})") == []
    assert page_sources("nothing") is None


def _gj(tmp_path: Path, doc: object, name: str = "l.geojson") -> Path:
    p = tmp_path / name
    p.write_text(json.dumps(doc) if not isinstance(doc, str) else doc)
    return p


BBOX = (0.0, 0.0, 1.0, 1.0)


def test_check_geojson(tmp_path: Path) -> None:
    good = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {"type": "Point", "coordinates": [0.5, 0.5]},
            }
        ],
    }
    assert check_geojson("g", _gj(tmp_path, good), BBOX, 10_000).errors == []
    assert check_geojson("g", _gj(tmp_path, good), BBOX, 10).errors[0].startswith("g: ")
    outside = {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [5, 5]}}],
    }
    assert "outside the AOI" in check_geojson("g", _gj(tmp_path, outside), BBOX, 10_000).errors[0]
    nan = '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"v":NaN},"geometry":null}]}'
    assert "NaN" in check_geojson("g", _gj(tmp_path, nan), BBOX, 10_000).errors[0]
    assert (
        "not a GeoJSON"
        in check_geojson("g", _gj(tmp_path, {"type": "Feature"}), BBOX, 10_000).errors[0]
    )
    nogeom = {"type": "FeatureCollection", "features": [{"type": "Feature"}]}
    assert "no geometry" in check_geojson("g", _gj(tmp_path, nogeom), BBOX, 10_000).errors[0]
    bad = {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [[None]]}}],
    }
    assert "malformed" in check_geojson("g", _gj(tmp_path, bad), BBOX, 10_000).errors[0]
    gc = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "GeometryCollection",
                    "geometries": [{"type": "Point", "coordinates": [0.5, 0.5]}],
                },
            }
        ],
    }
    assert check_geojson("g", _gj(tmp_path, gc), BBOX, 10_000).errors == []
    empty = {"type": "FeatureCollection", "features": []}
    assert check_geojson("g", _gj(tmp_path, empty), BBOX, 10_000).warnings


def test_check_layers(tmp_path: Path) -> None:
    r = check_layers(
        [
            {"id": "a", "file": "missing.geojson", "sources": ["zz"]},
            {"id": "b", "file": "x", "sources": []},
        ],
        tmp_path,
        SRC,
        BBOX,
        1000,
    )
    text = "\n".join(r.errors)
    assert "'zz'" in text
    assert "lists no sources" in text
    kinds = check_layers(
        [
            {"id": "k", "file": "x", "sources": ["s1"], "kind": "guessed"},
            {"id": "m", "file": "x", "sources": ["s1"], "kind": "modelled"},
            {"id": "n", "file": "x", "sources": ["s1"], "kind": "modelled", "method": "zz"},
        ],
        tmp_path,
        SRC,
        BBOX,
        1000,
        METH,
    )
    text = "\n".join(kinds.errors)
    assert "unknown kind 'guessed'" in text
    assert "layer m: modelled layer has no method" in text
    assert "method 'zz' is not in sources.toml" in text
    assert "not found" in text
