"""The openings of every wall by rule, and those that need OpenStreetMap: shop fronts beside its shops, the mouths of its passages through houses."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np
import shapely
from pyproj import Transformer

from .gateways import LINTEL, meet, through, ways
from .houses import Fit, Opening, clean, entrance_of, ruled, shape_of
from .survey import BRIDGE, Town

WINDOW, DOOR, PASSAGE = "Window", "Door", "ClosureSurface"
KINDS = {"casement1": (WINDOW, "casement1"), "casement2": (WINDOW, "casement2"), "casement3": (WINDOW, "casement3"), "cross": (WINDOW, "cross"), "office": (WINDOW, "office"),
         "cellar": (WINDOW, "cellar"), "french": (WINDOW, "french"), "stair": (WINDOW, "stair"), "church": (WINDOW, "church"), "shop": (WINDOW, "shop"),
         "door": (DOOR, "door"), "door_old": (DOOR, "door_tall"), "garage": (DOOR, "garage")}
MAPPED = 0.7   # confidence of a place the map names; what a rule places has 0.3 (config/houses.yaml)
SHY = 0.02     # metres of wall left round a mouth, so that the body stays closed


class Cut(NamedTuple):
    """An opening of a wall as it goes into the file: its outline in the wall's own coordinates, counter-clockwise from outside."""
    ring: np.ndarray
    type: str
    kind: str
    storey: int | None  # None: read from a photo, which counts none
    source: str
    confidence: float
    osm: tuple = ()


class Map(NamedTuple):
    """What OpenStreetMap knows of the ground: shops and the like as points, ways as lines."""
    shops: list  # (id, point)
    lines: list  # features with id, tags, xy


class Readings(NamedTuple):
    """What was read from photos: results only, by the survey's and the map's own names."""
    colours: dict = {}   # gml id -> (colour of the plaster, share of the wall that has this tone)
    openings: dict = {}  # wall -> its openings, in the place of those by rule
    passages: dict = {}  # high_m, arch_m, wide_m -> number of a way -> metres


def read_readings(paths: list[Path]) -> Readings:
    """From one file or several, each with some of `colours`, `openings` and `passages`."""
    doc = {k: v for path in paths for k, v in json.loads(Path(path).read_text(encoding="utf-8")).items() if k in Readings._fields}
    openings = {w: [Opening(o["kind"], *o["along"], *o["up"], source="photo", confidence=o["confidence"]) for o in some] for w, some in doc.get("openings", {}).items()}
    return Readings({g: tuple(c) for g, c in doc.get("colours", {}).items()}, openings, {k: {int(n): m for n, m in v.items()} for k, v in doc.get("passages", {}).items()})


def read_map(path: Path) -> Map:
    """A GeoJSON extract of OpenStreetMap in longitude and latitude, each feature with its `id` (node/1, way/2) and its tags."""
    turn = Transformer.from_crs(4326, 25832, always_xy=True).transform
    shops, lines = [], []
    for f in json.loads(Path(path).read_text(encoding="utf-8"))["features"]:
        xy = np.column_stack(turn(*np.atleast_2d(np.array(f["geometry"]["coordinates"], float)).T))
        if f["geometry"]["type"] == "Point":
            shops.append((f["id"], shapely.Point(xy[0])))
        else:
            lines.append(SimpleNamespace(id=f["id"], tags=f["properties"], xy=xy))
    return Map(shops, lines)


def shop_walls(town: Town, rules: dict, shops: list) -> dict[str, tuple]:
    """The walls on a street whose ground floor is a shop front, with the shops of the map that say so: none for a business house, which its function in the
    survey says."""
    near, tree, reach = {}, shapely.STRtree([p for _, p in shops]), rules["walls"]["shop_reach_m"]
    for h in town.houses:
        by_function = rules["classes"][h.kind].get("shops", False)
        for x in town.faces.get(h.gid, ()) if rules["classes"][h.kind].get("openings", True) else ():
            w = x.wall
            if not x.street or x.party or w.length < rules["walls"]["min_length_m"] or w.origin[2] - x.ground > rules["walls"]["on_ground_m"]:
                continue
            if by_function:
                near[f"{h.gid}/{w.index}"] = ()
            elif shops:
                there = tree.query(shapely.LineString([w.origin[:2], (w.origin + w.length * w.u)[:2]]), predicate="dwithin", distance=reach)
                if len(there):
                    near[f"{h.gid}/{w.index}"] = tuple(sorted(shops[k][0] for k in there))
    return near


def passages(town: Town, lines: list, seen: dict = {}) -> dict[str, list]:  # noqa: B006
    """The courses of the map's ways through each house, by its id. `seen`: heights and widths of single ones read from photos."""
    around = [p for p, g in zip(town.plots, town.owners) if not (town.records[g].function or "").startswith(BRIDGE)]
    some = ways(SimpleNamespace(features=([], lines), houses=around, height=town.ground), trams=False, seen=seen)
    return {g: s for g, s in meet(town.houses, [town.plot(h.gid) for h in town.houses], some).items() if s}


def lay(town: Town, cfg: dict, shops: dict[str, tuple], led: dict[str, list] = {}, only: set | None = None, seen: Readings = Readings()) -> tuple[dict, Counter]:  # noqa: B006, B008
    """The openings of the houses by their id and the index of the wall. `shops` as from `shop_walls`, `led` as from `passages`; `only`: these houses;
    `seen`: walls whose openings were read from a photo keep those."""
    out, count = {}, Counter()
    for h in town.houses:
        if only is not None and h.gid not in only:
            continue
        mine, faces = out.setdefault(h.gid, defaultdict(list)), town.faces.get(h.gid, [])
        if h.style == "open" or (town.records[h.gid].function or "").startswith(BRIDGE):
            continue
        plan = shape_of(h, cfg, any(f"{h.gid}/{x.wall.index}" in shops for x in faces))
        entrance = entrance_of(faces, cfg)
        gates, halls = through(h, led[h.gid], plan["sills"], h.colour, h.colour) if h.gid in led else ({}, [])
        for x in faces:
            w = x.wall
            flat = lambda r: np.column_stack([(r[:, :2] - w.origin[:2]) @ w.u[:2], r[:, 2] - w.origin[2]])  # noqa: B023, E731
            ring, holes = flat(x.ring), [flat(r) for r in x.holes]
            wall, named = shapely.make_valid(shapely.Polygon(ring, holes)), shops.get(f"{h.gid}/{w.index}", ())
            fit, read = Fit(w, ring, holes), seen.openings.get(f"{h.gid}/{w.index}")
            openings = ruled(h, x, fit, plan, cfg, entrance, f"{h.gid}/{w.index}" in shops)[0] if read is None else clean([Opening(**vars(o)) for o in read], fit)
            inner = wall.buffer(-0.01, join_style="mitre")
            for o in openings:
                if any(g.shuts_out(o.u0, o.u1, o.v0) for g in gates.get(w.index, ())):
                    continue
                if not inner.contains(shapely.box(o.u0, o.v0, o.u1, o.v1)):
                    count["left out, not whole on their wall"] += 1
                    continue
                of_map = o.pane == "shop" and named
                mine[w.index].append(Cut(np.array([(o.u0, o.v0), (o.u1, o.v0), (o.u1, o.v1), (o.u0, o.v1)]), *KINDS[o.pane], None if o.source == "photo" else o.storey,
                                         "rule, beside a shop of OpenStreetMap" if of_map else o.source, o.confidence, named if of_map else ()))
                count[KINDS[o.pane][1]] += 1
            for g in gates.get(w.index, ()):
                edge = np.clip(g.edge(), [g.u0 + SHY, -np.inf], [g.u1 - SHY, np.inf])
                free = shapely.intersection(shapely.make_valid(shapely.Polygon([(edge[0, 0], -1e3), *edge, (edge[-1, 0], -1e3)])), wall.buffer(-SHY, join_style="mitre"))
                there = shapely.Point((w.origin + (g.u0 + g.u1) / 2 * w.u)[:2])
                names = tuple(sorted({f"way/{way.name}" for way in min(halls, key=lambda q: q.floor.distance(there)).ways if way.name}))  # noqa: B023
                shown = any(int(n.split("/")[1]) in seen.passages.get("high_m", {}) for n in names)
                for part in shapely.get_parts(free):
                    if part.geom_type == "Polygon" and part.area > LINTEL ** 2 and not part.interiors:
                        mine[w.index].append(Cut(shapely.get_coordinates(shapely.geometry.polygon.orient(part.simplify(1e-3)).exterior)[:-1], PASSAGE, "passage", 0, "OpenStreetMap, height read from a photo" if shown else "OpenStreetMap, height by rule",
                                                 MAPPED, names))
                        count["passage"] += 1
    return out, count
