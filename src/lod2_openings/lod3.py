"""Stream boundary surfaces and openings (windows, doors) from CityGML 2.0 LoD3 buildings (TUM2TWIN).

For the facade evaluation and the QA, `iter_buildings` reads per building its
id, the polygons of every WallSurface, RoofSurface and GroundSurface, and every
Window or Door with all its vertices. Openings are taken from anywhere below
the building, so files that attach them to the wall (the CityGML rule) and
files that do not both work. For the buildings step, `iter_polygons` gives
every polygon with the semantic class of its nearest parent, and `lod2_match`
finds the LoD2 building a model stands for.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import shapely
from lxml import etree

BLDG = "http://www.opengis.net/citygml/building/2.0"
GML = "http://www.opengis.net/gml"
GML_ID = f"{{{GML}}}id"
OPENINGS = {"Window": "window", "Door": "door"}
KIND_OF = {"WallSurface": "wall", "RoofSurface": "roof", "GroundSurface": "ground", "Window": "opening",
           "Door": "opening", "BuildingInstallation": "installation"}
SURFACES = {"WallSurface": "walls", "RoofSurface": "roofs", "GroundSurface": "grounds"}


@dataclass
class Opening:
    kind: str  # window | door
    gml_id: str
    wall_id: str | None  # the WallSurface it hangs on, if the file nests it there
    points: np.ndarray  # (n, 3) every vertex of its polygons


@dataclass
class Building:
    gml_id: str
    walls: dict[str, list[np.ndarray]] = field(default_factory=dict)  # wall id -> rings (n, 3)
    roofs: dict[str, list[np.ndarray]] = field(default_factory=dict)
    grounds: dict[str, list[np.ndarray]] = field(default_factory=dict)
    openings: list[Opening] = field(default_factory=list)


def _rings(elem) -> list[np.ndarray]:
    """Every linear ring below elem, from gml:posList or a run of gml:pos."""
    out = []
    for ring in elem.iter(f"{{{GML}}}LinearRing"):
        pos_list = ring.find(f"{{{GML}}}posList")
        if pos_list is not None and pos_list.text:
            dim = int(pos_list.get("srsDimension", "3"))
            out.append(np.array(pos_list.text.split(), dtype=float).reshape(-1, dim)[:, :3])
        else:
            pts = [p.text.split() for p in ring.iter(f"{{{GML}}}pos") if p.text]
            if pts:
                out.append(np.array(pts, dtype=float)[:, :3])
    return out


def iter_buildings(path: Path) -> Iterator[Building]:
    for _, el in etree.iterparse(str(path), events=("end",), tag=f"{{{BLDG}}}Building", huge_tree=True):
        b = Building(el.get(GML_ID) or path.stem)
        for tag, attr in SURFACES.items():
            for k, surf in enumerate(el.iter(f"{{{BLDG}}}{tag}")):
                multi = [s for s in surf if etree.QName(s).localname.endswith("MultiSurface")]
                getattr(b, attr)[surf.get(GML_ID) or f"{attr[:-1]}{k}"] = [r for s in multi for r in _rings(s)]
        for op in el.iterfind(f".//{{{BLDG}}}opening/*"):
            kind = OPENINGS.get(etree.QName(op).localname)
            rings = _rings(op) if kind else []
            if rings:
                holder = op.getparent().getparent()
                wid = holder.get(GML_ID) if etree.QName(holder).localname == "WallSurface" else None
                b.openings.append(Opening(kind, op.get(GML_ID) or "", wid, np.vstack(rings)))
        yield b
        el.clear()
        while el.getprevious() is not None:
            del el.getparent()[0]


def iter_polygons(path: Path) -> Iterator[tuple[str, list[tuple[str, np.ndarray, list[np.ndarray]]]]]:
    """Per building: its gml:id and every polygon as (kind, exterior, interiors), the kind from the nearest
    semantic parent (wall, roof, ground, opening, installation; other without one), closing points dropped."""
    for _, el in etree.iterparse(str(path), events=("end",), tag=f"{{{BLDG}}}Building", huge_tree=True):
        polys = []
        for poly in el.iter(f"{{{GML}}}Polygon"):
            kind, up = "other", poly.getparent()
            while up is not None and up is not el:
                name = etree.QName(up).localname
                if name in KIND_OF:
                    kind = KIND_OF[name]
                    break
                up = up.getparent()
            rings = [r[:-1] if len(r) > 1 and np.allclose(r[0], r[-1]) else r for r in _rings(poly)]
            if rings and len(rings[0]) >= 3:
                polys.append((kind, rings[0], [r for r in rings[1:] if len(r) >= 3]))
        yield el.get(GML_ID) or path.stem, polys
        el.clear()
        while el.getprevious() is not None:
            del el.getparent()[0]


def lod2_match(path: Path, points: np.ndarray, lod2_ids: set, tree, footprint_ids: list) -> str | None:
    """The LoD2 building an LoD3 model stands for: the id with the file's number (DEBY_LOD3_n ->
    DEBY_LOD2_n), else the footprint (in `tree`, an STRtree) containing the model's centre."""
    number = re.findall(r"\d+", path.stem)
    if number and f"DEBY_LOD2_{number[-1]}" in lod2_ids:
        return f"DEBY_LOD2_{number[-1]}"
    hits = tree.query(shapely.Point(points[:, :2].mean(axis=0)), predicate="within")
    return footprint_ids[int(hits[0])] if len(hits) else None
