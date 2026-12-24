"""The survey's record of a piece of ground: its buildings as the rules see them, the terrain and the streets before their walls."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.merge import merge

from . import lod2
from .buildings import footprint_of
from .houses import ROOFED, Face, House, behind_galleries, covers, house_of, outward, rows_of_houses
from .facades import building_class
from .vector import read as read_layer

BRIDGE = "53"  # function codes of bridges and weirs, which LoD2 holds among its buildings: they keep their bodies and get no openings


class Ground:
    """DGM1 over a rectangle: heights at points, bilinear between the middles of its cells."""

    def __init__(self, tiles: list[Path], bbox: tuple) -> None:
        sources = [rasterio.open(p) for p in tiles]
        try:
            stack, at = merge(sources, bounds=bbox)
        finally:
            for s in sources:
                s.close()
        self.heights, self.cell = stack[0].astype(float), at.a
        self.west, self.north = at.c + at.a / 2, at.f - at.a / 2

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        xy, h = np.atleast_2d(xy), self.heights
        c = np.clip((xy[:, 0] - self.west) / self.cell, 0, h.shape[1] - 1.000001)
        r = np.clip((self.north - xy[:, 1]) / self.cell, 0, h.shape[0] - 1.000001)
        c0, r0 = c.astype(int), r.astype(int)
        fc, fr = c - c0, r - r0
        return (h[r0, c0] * (1 - fc) + h[r0, c0 + 1] * fc) * (1 - fr) + (h[r0 + 1, c0] * (1 - fc) + h[r0 + 1, c0 + 1] * fc) * fr


@dataclass
class Town:
    """The buildings whose middles lie in a rectangle, and what stands round them."""
    houses: list[House]
    records: dict  # gml id -> the survey's record (lod2.Building)
    surfaces: dict  # gml id -> its surfaces, all facing outwards
    faces: dict  # gml id -> its walls with what their layout has to know
    plots: list  # the outline of every building of the files, also of those that are only neighbours
    owners: list
    ground: Ground

    def plot(self, gid: str) -> shapely.Geometry:
        return self.plots[self._at[gid]]

    def __post_init__(self) -> None:
        self._at = {g: i for i, g in enumerate(self.owners)}


def streets(files: list[Path], bbox: tuple, uses: list[str]) -> shapely.STRtree:
    """The grounds of the survey's land use (ALKIS, Tatsaechliche Nutzung) that count as street."""
    out = []
    for f in files:
        path = f"/vsizip/{Path(f).as_posix()}" if str(f).endswith(".zip") else f
        table, shapes = read_layer(path, bbox=bbox, columns=["nutzart"])
        out += [g for g, u in zip(shapely.from_wkb(shapes), table["nutzart"]) if u in uses]
    return shapely.STRtree(out)


def read(lod2_files: list[Path], dgm1: list[Path], land_use: list[Path], bbox: tuple, cfg: dict, rules: dict) -> Town:
    """`cfg`, `rules`: config/houses.yaml and config/facades.yaml."""
    houses, records, surfaces, plots, owners, tops = [], {}, {}, [], [], []
    for path in lod2_files:
        for b in lod2.iter_buildings(path, surfaces=True):
            if b.gml_id in records or (plot := footprint_of(b)) is None or plot.is_empty:
                continue
            records[b.gml_id] = b
            plots.append(plot), owners.append(b.gml_id)
            tops.append(-np.inf if b.function == ROOFED else max(float(s.exterior[:, 2].max()) for s in b.surfaces))
            c = plot.centroid
            if not (bbox[0] <= c.x < bbox[2] and bbox[1] <= c.y < bbox[3]):
                continue
            surfaces[b.gml_id] = outward(b.surfaces)
            ground = float(b.attrs.get("HoeheGrund") or min(r[:, 2].min() for r in b.ground_rings))
            houses.append(house_of(b, "", building_class(b.function, rules)[0], plot.area, ground, ground, b.measured_height or 3.0, np.zeros(3)))
    town = Town(houses, records, surfaces, {}, plots, owners, Ground(dgm1, bbox))
    for h, look in zip(houses, rows_of_houses(houses, [town.plot(h.gid) for h in houses])):
        h.look = look
    walls = [(h, *x) for h in houses for x in h.walls]
    if not walls:
        return town
    only, tops = [w for _, w, *_ in walls], np.array(tops)
    middle = np.array([w.origin + w.u * w.length / 2 for w in only])
    n = np.array([w.n for w in only])
    before = middle + 0.3 * n
    level, behind = town.ground(before[:, :2]), behind_galleries(before, only, plots, tops)
    tree, street = streets(land_use, bbox, rules["walls"]["street_landuse"]), np.zeros(len(only), bool)
    for far in rules["walls"]["street_probe_m"]:
        street[tree.query(shapely.points((middle + far * n)[:, :2]), predicate="intersects")[0]] = True
    for k, ((h, w, ring, holes), cover) in enumerate(zip(walls, covers(only, plots, owners, tops))):
        town.faces.setdefault(h.gid, []).append(Face(w, ring, holes, float(level[k]), cover, bool(street[k]), w.origin[2] < h.ground + 1.0, k in behind))
    return town
