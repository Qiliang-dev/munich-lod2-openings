"""Four houses on level ground as the survey delivers them, for tests: one by itself, two in a row, and one of the business kind with a flat roof."""

import numpy as np

BBOX = (690000.0, 5334000.0, 690100.0, 5334100.0)
GROUND = 515.0
HOUSES = {  # west, south, east, north, eave, ridge, storeys, function
    "DEBY_LOD2_1": (10, 20, 26, 31, 13.4, 18.0, 4, "31001_1000"),
    "DEBY_LOD2_2": (40, 20, 54, 31, 13.4, 18.0, 4, "31001_1000"),
    "DEBY_LOD2_3": (54, 20, 68, 31, 13.4, 18.0, 4, "31001_1000"),
    "DEBY_LOD2_4": (74, 20, 92, 34, 12.0, 12.0, 3, "31001_2000"),
}


def rings(west, south, east, north, eave, ridge) -> list[tuple[str, np.ndarray]]:
    """The surfaces of a house with a gable at both ends, or a flat roof, counter-clockwise from outside."""
    e0, n0, z0, z1, z2, m = BBOX[0], BBOX[1], GROUND, GROUND + eave, GROUND + ridge, (south + north) / 2
    p = lambda x, y, z: (e0 + x, n0 + y, z)  # noqa: E731
    a, b, c, d = (west, south), (east, south), (east, north), (west, north)
    out = [("GroundSurface", [p(*a, z0), p(*d, z0), p(*c, z0), p(*b, z0)]), ("WallSurface", [p(*a, z0), p(*b, z0), p(*b, z1), p(*a, z1)]),
           ("WallSurface", [p(*c, z0), p(*d, z0), p(*d, z1), p(*c, z1)])]
    if ridge > eave:
        return out + [("WallSurface", [p(*b, z0), p(*c, z0), p(*c, z1), p(east, m, z2), p(*b, z1)]), ("WallSurface", [p(*d, z0), p(*a, z0), p(*a, z1), p(west, m, z2), p(*d, z1)]),
                      ("RoofSurface", [p(*a, z1), p(*b, z1), p(east, m, z2), p(west, m, z2)]), ("RoofSurface", [p(*c, z1), p(*d, z1), p(west, m, z2), p(east, m, z2)])]
    return out + [("WallSurface", [p(*b, z0), p(*c, z0), p(*c, z1), p(*b, z1)]), ("WallSurface", [p(*d, z0), p(*a, z0), p(*a, z1), p(*d, z1)]),
                  ("RoofSurface", [p(*a, z1), p(*b, z1), p(*c, z1), p(*d, z1)])]


def citygml(houses: dict = HOUSES) -> str:
    """The houses as the survey delivers them."""
    text = []
    for gid, (*box, eave, ridge, storeys, function) in houses.items():
        faces = "".join(f"<bldg:boundedBy><bldg:{kind}><bldg:lod2MultiSurface><gml:MultiSurface><gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing><gml:posList>"
                        f"{' '.join(f'{v:.3f}' for q in [*ring, ring[0]] for v in q)}</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>"
                        f"</gml:MultiSurface></bldg:lod2MultiSurface></bldg:{kind}></bldg:boundedBy>" for kind, ring in rings(*box, eave, ridge))
        text.append(f'<core:cityObjectMember><bldg:Building gml:id="{gid}"><core:creationDate>2024-01-01</core:creationDate><gen:stringAttribute name="HoeheGrund"><gen:value>{GROUND:.3f}'
                    f'</gen:value></gen:stringAttribute><bldg:function>{function}</bldg:function><bldg:roofType>{"3100" if ridge > eave else "1000"}</bldg:roofType>'
                    f'<bldg:measuredHeight>{ridge:.3f}</bldg:measuredHeight><bldg:storeysAboveGround>{storeys}</bldg:storeysAboveGround>{faces}</bldg:Building></core:cityObjectMember>')
    return ('<?xml version="1.0" encoding="UTF-8"?><core:CityModel xmlns:core="http://www.opengis.net/citygml/1.0" xmlns:bldg="http://www.opengis.net/citygml/building/1.0" '
            'xmlns:gen="http://www.opengis.net/citygml/generics/1.0" xmlns:gml="http://www.opengis.net/gml">' + "".join(text) + "</core:CityModel>")
