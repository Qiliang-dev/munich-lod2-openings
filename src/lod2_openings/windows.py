"""The windows of the TUM2TWIN models on the walls of the survey."""

import numpy as np
import re
import shapely
from collections import defaultdict
from pathlib import Path

from . import lod3


def lod3_windows(lod3_dir: Path, walls: dict, by_building: dict, footprints, footprint_ids: list,
                 plane_m: float = 1.5) -> tuple[dict, dict]:
    """TUM2TWIN LoD3 openings as rectangles (kind, u0, u1, v0, v1) on the nearest matching LoD2 wall of the
    matched building (by id, else by position); also the building match per LoD3 file."""
    truth, match = defaultdict(list), {}
    tree = shapely.STRtree(footprints)
    for path in sorted(lod3_dir.glob("*.gml")):
        number = re.findall(r"\d+", path.stem)[-1]  # "DEBY_LOD3_4906965" -> 4906965
        for b in lod3.iter_buildings(path):
            pts = np.vstack([r for rings in b.walls.values() for r in rings] or [o.points for o in b.openings])
            lod2_id = f"DEBY_LOD2_{number}"
            if lod2_id not in by_building:
                hits = tree.query(shapely.Point(pts[:, :2].mean(axis=0)), predicate="within")
                lod2_id = footprint_ids[hits[0]] if len(hits) else None
            match[path.stem] = lod2_id
            for o in b.openings:
                c = o.points.mean(axis=0)
                best = None
                for wid in by_building.get(lod2_id, []):
                    w = walls[wid]
                    rel = c - w.origin
                    u, v, dist = rel @ w.u, rel[2], rel @ w.n
                    if abs(dist) <= plane_m and -0.5 <= u <= w.length + 0.5 and -1.0 <= v <= w.eave + 6.0:
                        if best is None or abs(dist) < best[0]:
                            best = (abs(dist), wid)
                if best is not None:
                    w = walls[best[1]]
                    rel = o.points - w.origin
                    u, v = rel @ w.u, rel[:, 2]
                    truth[best[1]].append((o.kind, float(u.min()), float(u.max()), float(v.min()), float(v.max())))
    return dict(truth), match
