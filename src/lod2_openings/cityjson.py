"""CityJSON 2.0: every building a closed Solid whose walls have holes that windows and doors fill, each a semantic surface with its source and confidence."""

import json
from pathlib import Path

import numpy as np

SCALE = 0.001  # metres a step of the coordinates: the survey's own
CRS = "https://www.opengis.net/def/crs/EPSG/0/25832"
SURFACES = {"wall": "WallSurface", "roof": "RoofSurface", "ground": "GroundSurface", "closure": "ClosureSurface"}
KEPT = {"HoeheGrund": float, "HoeheDach": float, "NiedrigsteTraufeDesGebaeudes": float, "Gemeindeschluessel": str, "Grundrissaktualitaet": str, "DatenquelleDachhoehe": str,
        "DatenquelleLage": str, "DatenquelleBodenhoehe": str}  # the survey's own attributes, under its own names


class Vertices:
    """The corners of a file, each once, as whole steps from its zero."""

    def __init__(self, zero: tuple) -> None:
        self.zero, self.index = np.array(zero, float), {}

    def __call__(self, points: np.ndarray) -> list[int]:
        steps = np.rint((points - self.zero) / SCALE).astype(np.int64).tolist()
        return [self.index.setdefault(tuple(p), len(self.index)) for p in steps]


def solid(surfaces: list, faces: list, openings: dict, vertices: Vertices) -> dict:
    """The body of a building. `surfaces`: the survey's, facing outwards; `faces`: its walls in their frames; `openings`: by the index of their wall."""
    frame, k = {x.wall.index: x.wall for x in faces}, 0
    shell, semantics, values = [], [], []
    for s in surfaces:
        rings, own, fills = [vertices(s.exterior), *(vertices(r) for r in s.interiors)], {"type": SURFACES[s.kind]}, []
        at = len(semantics)
        semantics.append(own)
        if s.kind == "wall":
            for o in openings.get(k, ()):
                ring = vertices(frame[k].world(o.ring[:, 0], o.ring[:, 1]))
                rings.append(ring[::-1])
                fills.append([ring])
                semantics.append({"type": o.type, "parent": at, "kind": o.kind, **({} if o.storey is None else {"storey": o.storey}), "source": o.source, "confidence": o.confidence, **({"osm": list(o.osm)} if o.osm else {})})
            if fills:
                own["children"] = list(range(at + 1, at + 1 + len(fills)))
            k += 1
        shell += [rings, *fills]
        values += range(at, at + 1 + len(fills))
    return {"type": "Solid", "lod": "2", "boundaries": [shell], "semantics": {"surfaces": semantics, "values": [values]}}


def attributes(b, house, openings: dict, colour: tuple | None = None) -> dict:
    """What the survey says of a building, what the rules made of it, and the colour of its plaster where a photo showed it: (colour, share of the wall)."""
    out = {"function": b.function, "roofType": b.roof_type, "measuredHeight": b.measured_height, "storeysAboveGround": b.storeys_above_ground, "creationDate": b.creation_date, "ALKIS_id": b.external_id}
    out |= {k: cast(b.attrs[k]) for k, cast in KEPT.items() if b.attrs.get(k)}
    return {k: v for k, v in out.items() if v not in (None, "")} | {"openings_class": house.style, "openings_count": sum(map(len, openings.values()))} | (
        {"wall_colour": colour[0], "wall_colour_source": "photo", "wall_colour_confidence": colour[1]} if colour else {})


def model(town, openings: dict, zero: tuple, title: str, only=None, colours: dict = {}) -> dict:  # noqa: B006
    """The CityJSON of the buildings in `openings`, or of those of them in `only`. The `title` carries licence and credit: the schema's metadata have no
    field for them, and a file should say them by itself."""
    vertices, objects, houses = Vertices(zero), {}, {h.gid: h for h in town.houses}
    for gid in sorted(openings if only is None else set(openings) & set(only)):
        objects[gid] = {"type": "Building", "attributes": attributes(town.records[gid], houses[gid], openings[gid], colours.get(gid)),
                        "geometry": [solid(town.surfaces[gid], town.faces.get(gid, []), openings[gid], vertices)]}
    corners = np.array(list(vertices.index), np.int64).reshape(-1, 3)
    extent = [round(float(v), 3) for v in np.concatenate([corners.min(0), corners.max(0)]) * SCALE + np.tile(vertices.zero, 2)] if len(corners) else [0.0] * 6
    return {"type": "CityJSON", "version": "2.0", "metadata": {"geographicalExtent": extent, "referenceSystem": CRS, "title": title},
            "transform": {"scale": [SCALE] * 3, "translate": list(map(float, zero))}, "CityObjects": objects, "vertices": corners.tolist()}


def write(path: Path, doc: dict) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    return path.stat().st_size


def _mapped(nested: list, corners: list, index: dict) -> list:
    return [_mapped(x, corners, index) if isinstance(x, list) else index.setdefault(tuple(corners[x]), len(index)) for x in nested]


def overlaid(base: dict, layer: dict) -> dict:
    """A file with the buildings of a layer in the place of its own: base and OpenStreetMap layer in one, under the terms of both."""
    if base["transform"] != layer["transform"]:
        raise ValueError("the two files count from different zeros")
    index, objects = {}, {}
    for gid in base["CityObjects"]:
        doc = layer if gid in layer["CityObjects"] else base
        o = doc["CityObjects"][gid]
        objects[gid] = {**o, "geometry": [{**g, "boundaries": _mapped(g["boundaries"], doc["vertices"], index)} for g in o["geometry"]]}
    title = f"{base['metadata'].get('title', '')} | {layer['metadata'].get('title', '')}"
    return {**base, "metadata": {**base["metadata"], "title": title}, "CityObjects": objects, "vertices": [list(v) for v in index]}


def bare(doc: dict) -> dict:
    """The same bodies without openings, their walls whole: the survey's own, to tell its faults from the openings'."""
    objects, index = {}, {}
    for gid, o in doc["CityObjects"].items():
        geometry = []
        for g in o["geometry"]:
            kinds, (faces,), (values,) = g["semantics"]["surfaces"], g["boundaries"], g["semantics"]["values"]
            filled = {frozenset(f[0]) for f, v in zip(faces, values) if "parent" in kinds[v]}
            kept = [([r for r in f if frozenset(r) not in filled or r is f[0]], kinds[v]["type"]) for f, v in zip(faces, values) if "parent" not in kinds[v]]
            geometry.append({**g, "boundaries": _mapped([[f for f, _ in kept]], doc["vertices"], index), "semantics": {"surfaces": [{"type": t} for _, t in kept], "values": [list(range(len(kept)))]}})
        objects[gid] = {**o, "geometry": geometry}
    return {**doc, "CityObjects": objects, "vertices": [list(v) for v in index]}
