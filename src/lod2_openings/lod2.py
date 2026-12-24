"""Stream building records from BVV LoD2 CityGML 1.0 files (AdV profile).

Only what the pipeline uses is read: identifiers, the building attributes,
the generic string attributes of the building itself, the GroundSurface rings
and, on request, every boundary surface polygon. Elements are cleared as soon
as they are read, so tiles of 150 MB and more stream in constant memory.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from lxml import etree

NS = {
    "core": "http://www.opengis.net/citygml/1.0",
    "bldg": "http://www.opengis.net/citygml/building/1.0",
    "gen": "http://www.opengis.net/citygml/generics/1.0",
    "gml": "http://www.opengis.net/gml",
}
GML_ID = "{%s}id" % NS["gml"]
SURFACE_KINDS = {"WallSurface": "wall", "RoofSurface": "roof", "GroundSurface": "ground",
                 "ClosureSurface": "closure"}


@dataclass
class Surface:
    kind: str  # wall | roof | ground | closure
    exterior: np.ndarray  # (n, 3) x, y, z without the closing point
    interiors: list[np.ndarray] = field(default_factory=list)


@dataclass
class Building:
    gml_id: str
    function: str | None = None
    roof_type: str | None = None
    measured_height: float | None = None
    storeys_above_ground: int | None = None
    external_id: str | None = None  # ALKIS object id
    creation_date: str | None = None
    attrs: dict[str, str] = field(default_factory=dict)  # generic string attributes
    ground_rings: list[np.ndarray] = field(default_factory=list)  # (n, 3) x, y, z, closed
    surfaces: list[Surface] = field(default_factory=list)  # filled with surfaces=True
    has_terrain_intersection: bool = False
    has_parts: bool = False


def _number(text: str | None, cast=float):
    try:
        return cast(text) if text not in (None, "") else None
    except ValueError:
        return None


def _ring(pos) -> np.ndarray:
    values = np.array(pos.text.split(), dtype=float)
    ring = values.reshape(-1, int(pos.get("srsDimension", "3")))
    return ring[:-1] if len(ring) > 1 and np.array_equal(ring[0], ring[-1]) else ring


def iter_buildings(path: Path, surfaces: bool = False) -> Iterator[Building]:
    """The buildings of a CityGML file, or of an open one."""
    tag = "{%s}Building" % NS["bldg"]
    for _, el in etree.iterparse(path if hasattr(path, "read") else str(path), events=("end",), tag=tag, huge_tree=True,
                                 resolve_entities=False, no_network=True):
        b = Building(
            gml_id=el.get(GML_ID),
            function=el.findtext("bldg:function", namespaces=NS),
            roof_type=el.findtext("bldg:roofType", namespaces=NS),
            measured_height=_number(el.findtext("bldg:measuredHeight", namespaces=NS)),
            storeys_above_ground=_number(el.findtext("bldg:storeysAboveGround", namespaces=NS), int),
            external_id=el.findtext("core:externalReference/core:externalObject/core:name", namespaces=NS),
            creation_date=el.findtext("core:creationDate", namespaces=NS),
            attrs={a.get("name"): a.findtext("gen:value", default="", namespaces=NS)
                   for a in el.findall("gen:stringAttribute", NS)},
            has_terrain_intersection=next(el.iterfind(".//bldg:lod2TerrainIntersection", NS), None) is not None,
            has_parts=next(el.iterfind(".//bldg:consistsOfBuildingPart", NS), None) is not None,
        )
        for pos in el.iterfind(".//bldg:GroundSurface//gml:posList", NS):
            values = np.array(pos.text.split(), dtype=float)
            b.ground_rings.append(values.reshape(-1, int(pos.get("srsDimension", "3"))))
        if surfaces:
            for tag_name, kind in SURFACE_KINDS.items():
                for surf in el.iterfind(f"bldg:boundedBy/bldg:{tag_name}", NS):
                    for poly in surf.iterfind(".//gml:Polygon", NS):
                        ext = poly.find("gml:exterior/gml:LinearRing/gml:posList", NS)
                        if ext is None:
                            continue
                        b.surfaces.append(Surface(kind, _ring(ext), [
                            _ring(p) for p in poly.iterfind("gml:interior/gml:LinearRing/gml:posList", NS)]))
        yield b
        el.clear()
        while el.getprevious() is not None:
            del el.getparent()[0]


def overlapping(paths: list[Path], bounds) -> list[Path]:
    """LoD2 tiles named <e>_<n>.gml (2 km tiles, km) that overlap bounds (min_e, min_n, max_e, max_n)."""
    west, south, east, north = bounds
    keep = []
    for p in paths:
        m = re.fullmatch(r"(\d+)_(\d+)", p.stem)
        if m:
            e, n = int(m.group(1)) * 1000, int(m.group(2)) * 1000
            if e < east and e + 2000 > west and n < north and n + 2000 > south:
                keep.append(p)
    return keep
