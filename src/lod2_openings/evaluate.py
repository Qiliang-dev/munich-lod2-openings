"""How right are the openings? Against the windows of TUM2TWIN, modelled one by one on the TUM campus (LoD3, CC BY 4.0), on the same walls of the survey; and
the numbers of the rules, measured again on those windows."""

from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from .windows import lod3_windows
from . import layout

NEAR = 0.6    # metres between the middles of a drawn and a real window that count as one
ROW = 0.8     # metres between sills that belong to two rows
LARGEST = 3.5  # metres of width and height over which an opening is no single window


def middles(rects: list) -> np.ndarray:
    a = np.array(rects, float).reshape(-1, 4)
    return np.column_stack([a[:, 0] + a[:, 1], a[:, 2] + a[:, 3]]) / 2


def matched(real: list, drawn: list) -> tuple[int, int]:
    """How many real windows have a drawn one beside them, and how many drawn ones a real one. Rectangles: from, to along the wall, from, to up."""
    if not real or not drawn:
        return 0, 0
    d = np.linalg.norm(middles(real)[:, None] - middles(drawn)[None], axis=2) < NEAR
    return int(d.any(1).sum()), int(d.any(0).sum())


def by_chance(real: list, drawn: list) -> float:
    """The share of places that would count as right if a window were put anywhere among the windows of the wall."""
    at = middles(real + drawn)
    u, v = (np.arange(a - NEAR, b + NEAR, 0.1) for a, b in zip(at.min(0), at.max(0)))
    places = np.stack(np.meshgrid(u, v), -1).reshape(-1, 1, 2)
    return float((np.linalg.norm(places - middles(real)[None], axis=2) < NEAR).any(1).mean())


def score(walls: dict) -> dict:
    """`walls`: name -> (real, drawn) windows. The shares as means over walls, as the project counts them, and over all windows at once; what chance would
    give; and by how much the number of windows of a wall is wrong, the median over the walls."""
    rows = {w: (len(a), len(b), *matched(a, b)) for w, (a, b) in walls.items()}
    real, drawn, found, right = np.array(list(rows.values()), float).reshape(-1, 4).T
    share = lambda x, of: round(float(x.sum() / of.sum()), 3) if of.sum() else None  # noqa: E731
    mean = lambda x, of: round(float(np.where(of > 0, x / np.maximum(of, 1), 0.0).mean()), 3) if len(of) else None  # noqa: E731
    return {"walls": len(rows), "windows_real": int(real.sum()), "windows_drawn": int(drawn.sum()), "found_mean_of_walls": mean(found, real), "right_mean_of_walls": mean(right, drawn),
            "found_of_all": share(found, real), "right_of_all": share(right, drawn),
            "right_by_chance": round(float(np.mean([by_chance(a, b) for a, b in walls.values() if a])), 3) if any(a for a, _ in walls.values()) else None,
            "count_off_median": round(float(np.median(np.abs(drawn - real) / np.maximum(real, 1))), 3) if len(real) else None}


def rows_of(rects: list) -> list[list]:
    """Windows by their sills, from the lowest row to the highest."""
    out: list[list] = []
    for r in sorted(rects, key=lambda r: r[2]):
        if out and r[2] - median(q[2] for q in out[-1]) < ROW:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def numbers_of(fronts: list) -> dict:
    """The numbers of a class of houses, as config/houses.yaml has them, from its real windows. `fronts`: (length, eave over the foot of the wall, storeys, windows)
    of each wall; medians over the walls, for the size of windows over all of them."""
    got = defaultdict(list)
    for length, eave, storeys, rects in fronts:
        rects = [r for r in rects if 0.75 <= r[1] - r[0] <= LARGEST and 0.9 <= r[3] - r[2] <= LARGEST]
        rows = [r for r in rows_of(rects) if len(r) >= 2]
        under = [r for r in rows if median(q[2] for q in r) < eave - 0.6]
        if not under:
            continue
        sills = [median(q[2] for q in r) for r in under]
        got["top_sill_m"].append(eave - sills[-1])
        steps = [b - a for a, b in zip(sills, sills[1:]) if 2.2 <= b - a <= 4.5]
        if steps:
            got["storey_m"].append(median(steps))
            if storeys:
                got["spare_m"].append(eave - storeys * median(steps))
        widest = max(under, key=len)
        at = sorted((q[0] + q[1]) / 2 for q in widest)
        gaps = [b - a for a, b in zip(at, at[1:]) if b - a > 0.9]
        if gaps:
            got["pitch_m"].append(median(gaps))
        got["column_m"].append(length / len(at))
        got["margin_m"] += [at[0], length - at[-1]]
        got["window_w_m"] += [q[1] - q[0] for q in rects]
        got["window_h_m"] += [q[3] - q[2] for q in rects]
    out = {"walls": len(got["top_sill_m"]), "windows": len(got["window_w_m"])}
    for k in ("top_sill_m", "spare_m", "storey_m", "column_m", "pitch_m", "margin_m"):
        out[k] = round(float(median(got[k])), 2) if got[k] else None
    for k in ("window_w_m", "window_h_m"):
        out[k] = np.quantile(got[k], [0.25, 0.75]).round(2).tolist() if got[k] else None
    return out


def truth_of(town, folder: Path) -> dict[str, list]:
    """The windows of the LoD3 models on the survey's walls: wall -> rectangles."""
    walls = {f"{g}/{x.wall.index}": x.wall for g, some in town.faces.items() for x in some}
    by_building = defaultdict(list)
    for name, w in walls.items():
        by_building[w.building].append(name)
    found, _ = lod3_windows(folder, walls, by_building, town.plots, town.owners)
    return {w: [r[1:] for r in some if r[0] == "window"] for w, some in found.items() if any(r[0] == "window" for r in some)}


def drawn_on(openings: dict, wall: str) -> list:
    gid, index = wall.split("/")
    return [(*c.ring[:, 0][[0, 1]], *c.ring[:, 1][[0, 2]]) for c in openings.get(gid, {}).get(int(index), ()) if c.type == layout.WINDOW and c.kind not in ("cellar", "shop")]


def against(town, folder: Path, cfg: dict, rules: dict, truth: dict | None = None) -> dict:
    """The shares by class of house, and the numbers of each class measured on the real windows."""
    truth = truth_of(town, folder) if truth is None else truth
    openings, _ = layout.lay(town, cfg, layout.shop_walls(town, rules, []), only={w.split("/")[0] for w in truth})
    houses, faces = {h.gid: h for h in town.houses}, {f"{g}/{x.wall.index}": x for g, some in town.faces.items() for x in some}
    walls = {w: (real, drawn_on(openings, w)) for w, real in truth.items() if w.split("/")[0] in houses}
    out = {"all": score(walls), "by_class": {}}
    for style in sorted({houses[w.split("/")[0]].style for w in walls}):
        own = {w: v for w, v in walls.items() if houses[w.split("/")[0]].style == style}
        fronts = [(faces[w].wall.length, houses[w.split("/")[0]].eave + houses[w.split("/")[0]].ground - faces[w].wall.origin[2], houses[w.split("/")[0]].storeys, real) for w, (real, _) in own.items()]
        out["by_class"][style] = {"houses": len({w.split("/")[0] for w in own}), **score(own), "numbers": numbers_of(fronts)}
    return out
