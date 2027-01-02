"""The published record files: columns decode back to the records."""

from __future__ import annotations

import base64
import gzip
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import shapefile
from PIL import Image

from spatial_project.analysis.records import Records
from spatial_project.cli import main
from spatial_project.config import Settings
from spatial_project.datasources.natural_earth.fetch import THEMES
from spatial_project.pipeline.outputs import write_records
from spatial_project.pipeline.run import build_driver, output_nodes, run
from spatial_project.provenance.models import Registry
from tests.conftest import REPO
from tests.fakes import RouteSession
from tests.test_analysis import TAXA

SITE = REPO / "data" / "processed" / "site"


def column(folder: Path, name: str) -> np.ndarray:
    doc = json.loads((folder / f"{name}.json").read_text())
    return np.frombuffer(base64.b64decode(doc["data"]), dtype=doc["dtype"])


def test_columns_round_trip(settings_tmp: Settings) -> None:
    rec = Records(
        lon=np.array([-124.9, -121.123, -116.4]), lat=np.array([40.4, 44.5, 49.05]),
        day=np.array([1, 200, 366]), year=np.array([2001, 2020, 2024]),
        species=np.array([0, 1, 0]), elev=np.array([0, 1210, 4000]),
        taxa=[{"id": i, "name": "n", "common": "", "family": "", "butterfly": True} for i in (1, 2)],
    )  # fmt: skip
    folder = write_records(rec, (np.array([0, 1, 2]), [{}, {}, {}]), settings_tmp).parent
    ix = json.loads((folder / "index.json").read_text())
    off = ix["day_offsets"]
    assert (off[0], off[1], off[199], off[200], off[366]) == (0, 1, 1, 2, 3)
    w, _, e, _ = ix["bbox"]
    assert np.allclose(w + column(folder, "lon") / 65535 * (e - w), rec.lon, atol=1e-4)
    assert (column(folder, "elev").astype(int) * ix["elev_step_m"]).tolist() == [0, 1200, 4000]


def test_committed_data_is_consistent() -> None:
    folder = SITE / "records"
    ix = json.loads((folder / "index.json").read_text())
    cols = {c: column(folder, c) for c in ix["columns"]}
    assert all(len(c) == ix["count"] for c in cols.values())
    assert ix["day_offsets"][-1] == ix["count"] and ix["day_offsets"] == sorted(ix["day_offsets"])
    assert cols["species"].max() == len(ix["species"]) - 1
    hexes = json.loads((SITE / "layers" / "hexes.geojson").read_text())["features"]
    assert cols["hex"].max() == len(hexes) - 1 == ix["hexes"] - 1
    figs = {
        f["id"]: f.get("value") for f in json.loads((SITE / "figures.json").read_text())["figures"]
    }
    assert figs["n_records"] == ix["count"]
    assert figs["n_butterflies"] == sum(s[4] for s in ix["species"])


def test_every_writer_is_a_default_target() -> None:
    assert output_nodes(build_driver()) == [
        "write_basemap", "write_figures", "write_hexes_layer",
        "write_records", "write_relief", "write_sources",
    ]  # fmt: skip


def _shapefile(path: Path, kind: int, fields: dict[str, Any], geom: Any) -> None:
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=kind) as w:
        for name, value in fields.items():
            if isinstance(value, int):
                w.field(name, "N", 10)
            else:
                w.field(name, "C", 40)
        if kind == shapefile.POINT:
            w.point(*geom)
        elif kind == shapefile.POLYGON:
            w.poly([geom])
        else:
            w.line([geom])
        w.record(**fields)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for ext, buf in (("shp", shp), ("shx", shx), ("dbf", dbf)):
            z.writestr(f"ne.{ext}", buf.getvalue())


def test_whole_pipeline_offline(
    settings_tmp: Settings, registry: Registry, tmp_path: Path, monkeypatch: Any
) -> None:
    """Every writer runs from tiny raw files, and the sources get their fetch dates."""
    line, ring = [[-121, 44], [-120, 45]], [[-121, 44], [-121, 45], [-120, 45], [-121, 44]]
    point = (-121.3, 44.1)
    made = {
        "places": (shapefile.POINT, {"NAME": "Town", "SCALERANK": 7}, point),
        "peaks": (shapefile.POINT, {"NAME": "Peak", "ELEVATION": 3000}, point),
        "roads": (shapefile.POLYLINE, {"TYPE": "Freeway"}, line),
        "lakes": (shapefile.POLYGON, {"NAME": "Lake"}, ring),
        "lakes_na": (shapefile.POLYGON, {"NAME": "Lake 2"}, ring),
    }
    zips = {}
    for theme in THEMES:
        zips[theme] = tmp_path / f"{theme}.zip"
        _shapefile(zips[theme], *made.get(theme, (shapefile.POLYLINE, {"NAME": "x"}, line)))
    tile = io.BytesIO()
    Image.new("RGB", (256, 256), (131, 232, 0)).save(tile, "PNG")  # 1,000 m everywhere
    session = RouteSession({"https://s3": tile.getvalue()})
    monkeypatch.setattr(
        "spatial_project.datasources.terrain_tiles.fetch.create_session", lambda: session
    )
    monkeypatch.setattr(settings_tmp.terrain, "zoom", 5)
    rows = "1,47224/50/51,2024-06-01,45.0,-121.0,,\n2,60/61,2023-05-01,44.0,-120.0,,adult\n"
    obs = tmp_path / "obs.csv.gz"
    obs.write_bytes(
        gzip.compress(b"id,taxon_path,observed_on,lat,lon,accuracy_m,life_stage\n" + rows.encode())
    )
    towns = tmp_path / "towns.zip"
    cells = [""] * 19
    for i, v in {1: "Hamlet", 4: "44.9", 5: "-119.9", 7: "PPL", 8: "US", 14: "700"}.items():
        cells[i] = v
    with zipfile.ZipFile(towns, "w") as z:
        z.writestr("cities500.txt", "\t".join(cells) + "\n")
    taxa = tmp_path / "taxa.json"
    taxa.write_text(json.dumps(TAXA))
    run(
        settings_tmp,
        registry,
        overrides={
            "observations_raw": obs,
            "taxa_raw": taxa,
            "natural_earth_raw": zips,
            "towns_raw": towns,
        },
    )
    out = settings_tmp.site_data_dir
    assert json.loads((out / "records" / "index.json").read_text())["count"] == 2
    assert (column(out / "records", "elev").astype(int) * 20).tolist() == [1000, 1000]
    for layer in settings_tmp.layer:
        assert json.loads((out / layer.file).read_text())["features"], layer.id
    places = json.loads((out / "layers" / "places.geojson").read_text())["features"]
    assert [p["properties"]["name"] for p in places] == ["Town", "Hamlet"]
    sources = json.loads((out / "sources.json").read_text())["sources"]
    assert next(s for s in sources if s["id"] == "terrain_tiles")["retrieved"]
    assert set(json.loads((out / "relief.json").read_text())) == {"relief", "relief_wide"}


def test_cli_builds_the_site(tmp_path: Path, monkeypatch: Any, capsys: Any) -> None:
    monkeypatch.chdir(REPO)
    assert main(["build-site", "--strict", "--out", str(tmp_path / "site")]) == 0
    assert (tmp_path / "site" / "index.html").is_file()
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "keep.txt").write_text("x")
    assert main(["build-site", "--out", str(tmp_path / "other")]) == 1
    assert "refusing to delete" in capsys.readouterr().err
