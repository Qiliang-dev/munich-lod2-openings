"""Outlines and area vectors of the survey's polygons."""

import numpy as np
import shapely

from . import lod2


def newell(ring: np.ndarray) -> np.ndarray:
    """Area vector of a planar 3D ring (direction follows the ring order)."""
    p, q = ring, np.roll(ring, -1, axis=0)
    return 0.5 * np.array([np.sum((p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2])),
                           np.sum((p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0])),
                           np.sum((p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1]))])


def footprint_of(b: lod2.Building):
    polys = [shapely.Polygon(r[:, :2]) for r in b.ground_rings if len(r) >= 4]
    polys = [p if p.is_valid else shapely.make_valid(p) for p in polys]
    return shapely.union_all(polys) if polys else None
