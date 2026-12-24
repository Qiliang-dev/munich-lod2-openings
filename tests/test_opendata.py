"""The open release: the survey's houses with openings by rule as valid CityJSON, OpenStreetMap in a layer of its own."""

import json

import numpy as np
import pyogrio
import pytest
import rasterio
import shapely
from pyproj import Transformer
from rasterio.transform import from_origin

from lod2_openings.common import load_config
from lod2_openings.facades import load_rules
from lod2_openings import check, cityjson, evaluate, layout, survey
from little_town import BBOX, GROUND, HOUSES, citygml

CFG, RULES, ZERO = load_config("houses"), load_rules(), (690000.0, 5334000.0, 500.0)
SOUTH = {g: f"{g}/0" for g in HOUSES}  # the street runs along the south of the town


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    home = tmp_path_factory.mktemp("survey")
    (home / "690_5334.gml").write_text(citygml(), encoding="utf-8")
    with rasterio.open(home / "dgm1.tif", "w", driver="GTiff", width=100, height=100, count=1, dtype="float32", crs="EPSG:25832", transform=from_origin(BBOX[0], BBOX[3], 1, 1)) as ds:
        ds.write(np.full((100, 100), GROUND, np.float32), 1)
    street = [shapely.box(690000, 5334000, 690100, 5334018), shapely.box(690000, 5334040, 690100, 5334100)]
    pyogrio.raw.write(home / "land_use.gpkg", geometry=shapely.to_wkb(np.array(street)), field_data=[np.array(["Straßenverkehr", "Wohnbaufläche"], object)], fields=["nutzart"],
                      layer="Nutzung", driver="GPKG", geometry_type="Polygon", crs="EPSG:25832")
    back = Transformer.from_crs(25832, 4326, always_xy=True).transform
    at = lambda *xy: [list(back(690000 + x, 5334000 + y)) for x, y in xy]  # noqa: E731
    line = lambda i, tags, *xy: {"type": "Feature", "id": f"way/{i}", "properties": tags, "geometry": {"type": "LineString", "coordinates": at(*xy)}}  # noqa: E731
    (home / "osm.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": "node/7", "properties": {"shop": "bakery"}, "geometry": {"type": "Point", "coordinates": at((18, 24))[0]}},
        line(8, {"highway": "service", "tunnel": "building_passage"}, (47, 20), (47, 31)), line(9, {"highway": "service"}, (47, 31), (47, 60)), line(10, {"highway": "service"}, (47, 5), (47, 20))]}), encoding="utf-8")
    return home


@pytest.fixture(scope="module")
def town(files):
    return survey.read([files / "690_5334.gml"], [files / "dgm1.tif"], [files / "land_use.gpkg"], BBOX, CFG, RULES)


@pytest.fixture(scope="module")
def base(town):
    return layout.lay(town, CFG, layout.shop_walls(town, RULES, []))[0]


@pytest.fixture(scope="module")
def mapped(town, files):
    of_map = layout.read_map(files / "osm.geojson")
    shops, led = layout.shop_walls(town, RULES, of_map.shops), layout.passages(town, of_map.lines)
    return layout.lay(town, CFG, shops, led, {w.split("/")[0] for w, names in shops.items() if names} | set(led))[0]


def kinds(openings):
    return [c.kind for cuts in openings.values() for c in cuts]


def semantics(doc, gid):
    return [k for k in doc["CityObjects"][gid]["geometry"][0]["semantics"]["surfaces"] if "parent" in k]


def test_the_survey_is_read_as_it_is(town):
    assert [h.gid for h in town.houses] == list(HOUSES) and [h.style for h in town.houses] == ["mid", "mid", "mid", "office"]
    assert {f"{g}/{x.wall.index}" for g, some in town.faces.items() for x in some if x.street} == set(SOUTH.values())
    party = {f"{g}/{x.wall.index}" for g, some in town.faces.items() for x in some if x.party}
    assert party == {"DEBY_LOD2_2/2", "DEBY_LOD2_3/3"}
    assert town.ground(np.array([[690050.2, 5334050.7]]))[0] == pytest.approx(GROUND)


def test_the_base_layer_knows_nothing_of_the_map(base):
    assert all(kinds(o).count("door") + kinds(o).count("door_tall") == 1 for o in base.values())
    assert "shop" in kinds(base["DEBY_LOD2_4"]) and not any("shop" in kinds(base[g]) for g in list(HOUSES)[:3])  # by its function in the survey
    assert "passage" not in sum(map(kinds, base.values()), [])
    assert all(c.source == "rule" and c.confidence == 0.3 and not c.osm for o in base.values() for cuts in o.values() for c in cuts)


def test_the_layer_of_the_map_has_only_the_houses_it_changes(base, mapped):
    assert set(mapped) == {"DEBY_LOD2_1", "DEBY_LOD2_2"}
    shops = [c for c in mapped["DEBY_LOD2_1"][0] if c.kind == "shop"]
    assert shops and all(c.osm == ("node/7",) and "OpenStreetMap" in c.source for c in shops)
    mouths = {i: [c for c in cuts if c.kind == "passage"] for i, cuts in mapped["DEBY_LOD2_2"].items()}
    assert [i for i, m in mouths.items() if m] == [0, 1] and all(c.osm == ("way/8",) and c.type == "ClosureSurface" and c.confidence == 0.7 for m in mouths.values() for c in m)
    (mouth,) = mouths[0]
    u, v = mouth.ring.min(0), mouth.ring.max(0)
    assert v[1] == pytest.approx(3.5, abs=0.05) and 5 < u[0] < 7 < v[0] < 9
    assert not any(c.ring[:, 0].max() > u[0] and c.ring[:, 0].min() < v[0] and c.ring[:, 1].min() < v[1] for c in mapped["DEBY_LOD2_2"][0] if c is not mouth)


def test_what_a_photo_showed_takes_the_place_of_the_rule_and_says_so(town, files, base, tmp_path):
    wall, first = "DEBY_LOD2_1/0", {"kind": "casement2", "along": [3.111, 4.222], "up": [5.0, 6.5], "confidence": 0.7}
    (tmp_path / "readings.json").write_text(json.dumps({"about": "", "colours": {"DEBY_LOD2_1": ["#c9832b", 0.4]}, "openings": {wall: [first, {**first, "kind": "door", "along": [6.0, 7.4], "up": [0.05, 2.4], "confidence": 0.5}]}}), encoding="utf-8")
    (tmp_path / "passages.json").write_text(json.dumps({"about": "", "passages": {"high_m": {"8": 5.0}, "arch_m": {"8": 1.5}, "wide_m": {}}}), encoding="utf-8")
    seen, of_map = layout.read_readings([tmp_path / "readings.json", tmp_path / "passages.json"]), layout.read_map(files / "osm.geojson")
    led = layout.passages(town, of_map.lines, seen.passages)
    openings = layout.lay(town, CFG, layout.shop_walls(town, RULES, []), led, seen=seen)[0]
    cuts = openings["DEBY_LOD2_1"][0]
    assert [(c.kind, c.source, c.confidence, c.storey) for c in sorted(cuts, key=lambda c: c.kind)] == [("casement2", "photo", 0.7, None), ("door", "photo", 0.5, None)]
    assert np.allclose(next(c for c in cuts if c.type == "Window").ring[[0, 2]], [(3.111, 5.0), (4.222, 6.5)])
    assert kinds({1: openings["DEBY_LOD2_1"][1]}) == kinds({1: base["DEBY_LOD2_1"][1]}) and openings["DEBY_LOD2_4"][0][0].source == "rule"  # other walls keep the rule
    mouth = next(c for c in openings["DEBY_LOD2_2"][0] if c.kind == "passage")
    assert "read from a photo" in mouth.source and mouth.ring[:, 1].max() == pytest.approx(5.0, abs=0.05) and len(mouth.ring) > 10  # an arch
    doc = cityjson.model(town, openings, ZERO, "", colours=seen.colours)
    assert check.summary(doc)["valid"] == 4 and all("storey" not in k for k in semantics(doc, "DEBY_LOD2_1") if k["source"] == "photo")
    said = doc["CityObjects"]["DEBY_LOD2_1"]["attributes"]
    assert (said["wall_colour"], said["wall_colour_source"], said["wall_colour_confidence"]) == ("#c9832b", "photo", 0.4)
    assert not any(k.startswith("wall_colour") for k in doc["CityObjects"]["DEBY_LOD2_2"]["attributes"])


def test_every_body_is_closed_and_says_where_its_openings_come_from(town, base, mapped, tmp_path):
    for openings in (base, mapped):
        doc = cityjson.model(town, openings, ZERO, "town")
        said = check.summary(doc)
        assert said["valid"] == said["buildings"] == len(openings) and not said["faults"]
        assert said["openings"] == sum(len(c) for o in openings.values() for c in o.values()) > 20
        assert {g["lod"] for o in doc["CityObjects"].values() for g in o["geometry"]} == {"2"}
        assert all({"kind", "source", "confidence"} <= set(k) for g in openings for k in semantics(doc, g))
        assert cityjson.write(tmp_path / "town.city.json", doc) and json.loads((tmp_path / "town.city.json").read_text(encoding="utf-8")) == doc
    corners = np.array(doc["vertices"]) * 0.001 + ZERO
    assert np.allclose([corners.min(0), corners.max(0)], np.reshape(doc["metadata"]["geographicalExtent"], (2, 3)))
    assert corners[:, 0].min() == 690010 and corners[:, 2].max() == GROUND + 18


def test_the_check_finds_what_is_broken(town, base):
    def broken(change):
        doc = cityjson.model(town, base, ZERO, "")
        g = doc["CityObjects"]["DEBY_LOD2_1"]["geometry"][0]
        change(g["boundaries"][0], g["semantics"]["surfaces"], doc["vertices"])
        return check.summary(doc)["with_faults"].get("DEBY_LOD2_1", [])
    assert broken(lambda *_: None) == []
    assert "not closed" in broken(lambda faces, *_: faces.pop())
    assert "opening beside its hole" in broken(lambda faces, *_: next(f for f in faces if len(f) > 1).pop())
    assert "inside out" in broken(lambda faces, *_: [r.reverse() for f in faces for r in f])

    def bent(faces, _, corners):
        corners[faces[2][0][0]][1] += 400
    assert "face not flat" in broken(bent)


def test_the_reports_of_old_and_new_versions_of_val3dity_are_understood(tmp_path):
    fine, error = {"id": "a", "validity": True, "errors": []}, {"code": 204, "description": "NON_PLANAR_POLYGON_NORMALS_DEVIATION"}
    new = {"val3dity_version": "2.7.0", "features": [fine, {"id": "b", "validity": False, "errors": [error, error]}]}
    old = {"val3dity_version": "2.2.0", "features": [{**fine, "primitives": [{"errors": []}]}, {"id": "b", "validity": False, "errors": [], "primitives": [{"errors": [error]}]}]}
    for report in (new, old):
        said = check.verdict(report)
        assert (said["buildings"], said["valid"], said["codes"], said["wrong"]) == (2, 1, {"204": 1}, {"b": [204]})
    assert check.iso19107(tmp_path / "town.city.json", "no-such-program") is None


def test_without_openings_the_survey_s_own_body_is_left(town, base):
    doc = cityjson.bare(cityjson.model(town, base, ZERO, ""))
    assert check.summary(doc)["openings"] == 0 and check.summary(doc)["valid"] == 4
    assert [len(o["geometry"][0]["boundaries"][0]) for o in doc["CityObjects"].values()] == [7, 7, 7, 6]
    assert len(doc["vertices"]) == 10 * 3 - 5 + 8  # the row shares the corners of its party wall


def test_base_and_layer_go_together(town, base, mapped):
    a, b = (cityjson.model(town, o, ZERO, text) for o, text in ((base, "CC BY 4.0"), (mapped, "ODbL 1.0")))
    both = cityjson.overlaid(a, b)
    assert set(both["CityObjects"]) == set(HOUSES) and check.summary(both)["valid"] == 4
    assert semantics(both, "DEBY_LOD2_1") == semantics(b, "DEBY_LOD2_1") and semantics(both, "DEBY_LOD2_4") == semantics(a, "DEBY_LOD2_4")
    assert both["metadata"]["title"] == "CC BY 4.0 | ODbL 1.0"


def test_the_measure_counts_what_is_near_and_knows_chance(town, base):
    grid = [(u, u + 1.2, v, v + 1.5) for u in (1.0, 4.0, 7.0) for v in (1.0, 4.0)]
    moved = [(a + 0.5, b + 0.5, c, d) for a, b, c, d in grid]
    far = [(a + 1.5, b + 1.5, c + 1.5, d + 1.5) for a, b, c, d in grid]
    said = evaluate.score({"near": (grid, moved), "far": (grid, far[:3])})
    assert (said["found_mean_of_walls"], said["right_mean_of_walls"], said["windows_real"], said["windows_drawn"]) == (0.5, 0.5, 12, 9)
    assert 0.1 < said["right_by_chance"] < 0.35 and said["count_off_median"] == 0.25
    fronts = [(10.0, 8.0, 2, [(u, u + 1.2, v, v + 1.5) for u in (1.0, 4.0, 7.0) for v in (1.5, 4.5)])]
    numbers = evaluate.numbers_of(fronts)
    assert (numbers["top_sill_m"], numbers["storey_m"], numbers["spare_m"], numbers["pitch_m"]) == (3.5, 3.0, 2.0, 3.0) and numbers["window_w_m"] == [1.2, 1.2]
    drawn = evaluate.drawn_on(base, "DEBY_LOD2_1/0")
    assert len(drawn) == sum(c.type == "Window" and c.kind != "cellar" for c in base["DEBY_LOD2_1"][0]) and all(a < b and c < d for a, b, c, d in drawn)
