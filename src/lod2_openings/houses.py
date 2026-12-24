"""The rules: what kind of house the survey shows, where its rows and columns of windows are, where its doors stand.

Rows hang from the eave of the house, columns keep a pitch, doors stand on the street; the houses of a row, touching and equally high, share
one look. The numbers are in config/houses.yaml."""

import math
import numpy as np
import shapely
from collections import Counter
from dataclasses import dataclass, field
from typing import NamedTuple

from . import lod2
from .buildings import newell
from .common import between, chance, seed_of
from .facades import Wall, wall_frame

FLAT = "1000"
ROOFED = "51009_1610"  # a roof on posts; LoD2 draws it as a solid block down to the ground
GALLERY = 4.6     # metres a stack of balconies reaches out at the most; a deeper roof has nothing under it
ANNEX = 5.0       # metres up to which a neighbour is an annex: over its roof the wall goes on with windows, over a house it is a fire wall


@dataclass
class House:
    gid: str
    tile: str
    function: str
    kind: str  # building class of config/facades.yaml
    roof_type: str
    storeys: int | None
    ground: float  # H of the ground in LoD2
    skirt: float  # H the walls reach down to
    eave: float  # main eave above the ground
    area: float
    colour: np.ndarray  # plaster, linear
    walls: list = field(default_factory=list)  # (Wall, ring, holes)
    roofs: list = field(default_factory=list)  # (ring, holes)
    leftover: list = field(default_factory=list)  # wall polygons too low or slanted to carry openings
    style: str = "mid"
    look: int = 0  # seed shared by the houses of a row


@dataclass
class Side(Wall):
    """A wall whose `eave` is the lowest point of its upper edge; `level` is the height of its highest level piece, 0 if it has none."""

    level: float = 0.0


def upper_edge(uv: np.ndarray) -> tuple[float, float]:
    """The lowest point of the upper edge of a wall given as (metres along, metres up), and the height of its highest level piece of 2 m or more.
    The lowest corner alone is no eave: a wall has corners on its sides too, where a lower neighbour's roof meets it."""
    a, b = uv, np.roll(uv, -1, axis=0)
    turn = a[:, 0] > b[:, 0]
    a, b = np.where(turn[:, None], b, a), np.where(turn[:, None], a, b)
    a, b = a[b[:, 0] - a[:, 0] > 0.02], b[b[:, 0] - a[:, 0] > 0.02]
    cut = np.unique(np.concatenate([a[:, 0], b[:, 0]]))
    low, level = np.inf, 0.0
    for u0, u1 in zip(cut, cut[1:]):
        if u1 - u0 < 0.02:
            continue
        over = (a[:, 0] <= u0 + 1e-6) & (b[:, 0] >= u1 - 1e-6)
        if not over.any():
            continue
        rise = (b[over, 1] - a[over, 1]) / (b[over, 0] - a[over, 0])
        ends = np.stack([a[over, 1] + (u - a[over, 0]) * rise for u in (u0, u1)], 1)
        top = ends[ends.sum(1).argmax()]
        low = min(low, top.min())
        k = int(ends.sum(1).argmax())
        if abs(rise[k]) < 0.03 and (b[over, 0] - a[over, 0])[k] >= 2.0:
            level = max(level, float(top.max()))
    return (float(low) if np.isfinite(low) else 0.0), level


@dataclass
class Opening:
    pane: str
    u0: float
    u1: float
    v0: float
    v1: float
    storey: int = 0
    bay: int = 0
    trim: bool = False  # a plaster band around it
    hood: bool = False
    shutters: bool = False
    source: str = "rule"
    confidence: float = 0.3


def main_eave(walls: list, ground: float, height: float) -> float:
    """The eave that most square metres of wall end at: a long low annex is not the house."""
    weight: Counter = Counter()
    foot = [(w, ring) for w, ring, _ in walls if w.origin[2] < ground + 1.0]
    for w, ring in foot:
        if w.top - w.eave < 1.5:
            u, z = (ring[:, :2] - w.origin[:2]) @ w.u[:2], ring[:, 2] - w.origin[2]
            weight[round(w.eave * 4) / 4] += abs(u @ np.roll(z, -1) - np.roll(u, -1) @ z) / 2
    return max(weight, key=lambda e: (weight[e], e)) if weight else min([w.eave for w, _ in foot] or [height])


def style_of(kind: str, roof_type: str, storeys: int | None, eave: float, area: float) -> str:
    flat = roof_type == FLAT
    n = storeys or max(1, round((eave - 1.0) / 3.0))
    storey = (eave - 1.6) / n if n else eave
    if kind == "structure" or eave < 2.2 or area < 14:
        return "shed"
    if kind == "church":
        return "church"
    if kind == "default" and (eave < 3.6 or (area < 70 and eave < 9 and (storeys or 0) < 3)):  # a narrow one with storeys is a wing or a staircase
        return "shed"
    if kind in ("public", "education"):
        return "civic"
    if kind == "business":
        return "office" if flat or eave > 24 else ("old" if storey >= 3.2 and n >= 3 else "mid")
    if n >= 7 or (flat and n >= 3):
        return "late"
    if eave < 7.2 and n <= 2:
        return "house"
    if storey >= 3.45 and n >= 3 and not flat:  # measured: post-war fronts reach 3.4
        return "old"
    return "mid"


def rows_of_houses(houses: list[House], footprints: list) -> list[int]:
    """One seed per row: houses that touch, of one style and roof, within half a metre of the same eave."""
    parent = list(range(len(houses)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    tree = shapely.STRtree(footprints)
    a, b = tree.query(footprints, predicate="dwithin", distance=0.15)
    for i, j in zip(a.tolist(), b.tolist()):
        if i < j:
            p, q = houses[i], houses[j]
            if p.style == q.style and p.style != "shed" and p.roof_type == q.roof_type and abs(p.eave + p.ground - q.eave - q.ground) < 0.5:
                ri, rj = root(i), root(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    return [seed_of(houses[root(i)].gid) for i in range(len(houses))]


def sills_of(house: House, cfg: dict, shops: bool) -> tuple[list[float], float, float]:
    """Sill heights above the house's ground, the storey height and the window height."""
    s, look = cfg["styles"][house.style], house.look
    eave, n = house.eave, house.storeys
    if house.style in ("house", "mid"):
        spare, a = s["spare_m"], s["top_sill_m"]
        n = n or max(1, round((eave - spare) / s["storey_m"]))
        while n > 1 and (eave - spare) / n < 2.35:
            n -= 1
        if (eave - spare) / n > 3.6 and eave < 16:
            n += 1
        h = min((eave - spare) / n, s["max_storey_m"]) if n > 1 else s["storey_m"]
        sills = [eave - a - k * h for k in range(n)][::-1]
        if sills[0] - h >= 0.9:
            sills = [sills[0] - h] + sills
        if len(sills) == 1:
            sills = [max(0.7, min(sills[0], 1.9))]
        return [z for z in sills if z >= 0.55], h, min(between(look, 1, s["window_h_m"]), 0.6 * h)
    base, top = s.get("base_m", 0.5), s.get("top_m", 0.5)
    n = n or max(1, round((eave - base - top) / s["storey_m"]))
    while n > 1 and (eave - base - top) / n < 2.4:
        n -= 1
    if (eave - base - top) / n > 5.2:
        n = max(1, round((eave - base - top) / s["storey_m"]))
    first = s.get("shop_storey_m", 0.0) if shops and n > 1 else 0.0
    if first and (eave - top - first) / (n - 1) < 2.5:
        first = 0.0
    h = (eave - top - first) / (n - 1) if first else (eave - base - top) / n
    floors = [0.0] + [first + k * h for k in range(n - 1)] if first else [base + k * h for k in range(n)]
    height = between(look, 1, s["window_h_m"]) if "window_h_m" in s else min(max(s["window_h_share"] * h, 1.2), 2.5)
    return [f + s["sill_m"] for f in floors], h, min(height, h - s["sill_m"] - 0.25)


def columns_of(length: float, s: dict, gable: bool) -> list[float]:
    m = max(1, round(length / (s["gable_column_m"] if gable and "gable_column_m" in s else s["column_m"])))
    if m == 1:
        return [length / 2]
    pitch = (length - 2 * s["margin_m"]) / (m - 1)
    if not gable:
        pitch = min(pitch, s.get("pitch_m", 99.0))
    return [length / 2 + (k - (m - 1) / 2) * pitch for k in range(m)]


class Face(NamedTuple):
    """A wall of a house and what its layout has to know."""
    wall: Side
    ring: np.ndarray
    holes: list
    ground: float  # H of the terrain before it
    cover: tuple  # how high it is hidden along its length (`covers`)
    street: bool
    low: bool  # it stands on the ground
    loggia: bool  # a stack of balconies stands before it

    @property
    def bare(self) -> float:
        """The share of it with nothing before it."""
        return float((self.cover[1] <= 0).mean())

    @property
    def party(self) -> bool:
        return bool(np.isinf(self.cover[1]).mean() > 0.9)


def entrance_of(faces: list[Face], cfg: dict) -> Side | None:
    """The wall with the entrance: the longest free one on the street, else the longest free one."""
    free = [x for x in faces if x.bare >= 0.5 and x.low and x.wall.length >= cfg["door"]["min_wall_m"]]
    on_street = [x for x in free if x.street]
    best = max(on_street or free, key=lambda x: (x.bare > 0.95, x.wall.length, -x.wall.index), default=None)
    return None if best is None else best.wall


def pane_of(width: float, height: float, style: str) -> str:
    if style == "office":
        return "office"
    if height / width > 1.62 and height > 1.65:
        return "cross"
    return "casement1" if width < 0.86 else ("casement2" if width < 1.62 else "casement3")


class Fit:
    """Whether a rectangle lies inside a wall polygon with a margin."""

    def __init__(self, wall: Wall, ring_uv: np.ndarray, holes_uv: list) -> None:
        self.length, self.eave = wall.length, wall.eave
        self.box = len(ring_uv) == 4 and not holes_uv and wall.top - wall.eave < 0.05
        self.poly = None
        if not self.box:
            p = shapely.Polygon(ring_uv, [h for h in holes_uv if len(h) >= 3])
            self.poly = (p if p.is_valid else shapely.make_valid(p)).buffer(-0.24, join_style="mitre")
            shapely.prepare(self.poly)

    def __call__(self, u0: float, u1: float, v0: float, v1: float) -> bool:
        if self.box:
            return u0 >= 0.24 and u1 <= self.length - 0.24 and v1 <= self.eave - 0.2
        return bool(self.poly.contains(shapely.box(u0, max(v0, 0.26), u1, v1)))


def front(wall: Wall, fit: Fit, house: House, cfg: dict, plan: dict, lift: float, street: bool, doors: int, shop: bool,
          rear: bool, garage: bool) -> tuple[list[Opening], list[dict]]:
    """Openings and hung parts of one wall. `plan` is what the house shares over its walls (rows, sizes, flags);
    `lift` the wall's base above the house's ground; `doors` how many entrances stand here."""
    s, look = cfg["styles"][house.style], house.look
    length = wall.length
    out: list[Opening] = []
    hung: list[dict] = []
    own = seed_of(f"{house.gid}/{wall.index}")
    at_ground = lift < 1.0
    ground = plan["terrain"] - lift  # the terrain along this wall, above the wall's base

    if house.style == "shed":
        if garage and at_ground:
            g = cfg["garage"]
            m = max(1, int((length - 0.4) // (g["width_m"] + 0.4)))
            for k in range(m if length >= g["width_m"] + 0.5 else 0):
                c = length * (k + 0.5) / m
                rect = (c - g["width_m"] / 2, c + g["width_m"] / 2, max(ground, 0.0) + 0.02, max(ground, 0.0) + min(g["height_m"], wall.eave - 0.35))
                if fit(*rect) and rect[3] - rect[2] > 1.7:
                    out.append(Opening("garage", *rect, 0, k))
        return out, hung
    if house.style == "church":
        m = max(1, round(length / s["column_m"])) if length > 4 else 0
        w = between(look, 2, s["window_w_m"])
        for k in range(m):
            c = length * (k + 0.5) / m
            v0 = max(2.4, 0.22 * wall.eave)
            v1 = min(wall.eave - 0.8, v0 + 8.0)
            if v1 - v0 > 1.8 and fit(c - w / 2, c + w / 2, v0, v1):
                out.append(Opening("church", c - w / 2, c + w / 2, v0, v1, 0, k, trim=True))
        if doors and at_ground and length > 5:
            c = length / 2
            rect = (c - 1.0, c + 1.0, max(ground, 0.0) + 0.05, max(ground, 0.0) + 3.4)
            if fit(*rect) and not any(o.u0 < rect[1] + 0.2 and rect[0] - 0.2 < o.u1 and o.v0 < rect[3] + 0.2 for o in out):
                out.append(Opening("door_old", *rect))
        return out, hung

    level = max(wall.eave, getattr(wall, "level", 0.0))
    gable = wall.top - level > 1.5
    sills, h, wh = list(plan["sills"]), plan["storey"], plan["window_h"]
    while sills and sills[-1] + h + wh + 0.35 < lift + level:  # a tower over the eave that most of the house has goes on in its storeys
        sills.append(sills[-1] + h)
    if lift > 2.4 and level > 2.2 and not any(z >= lift + 0.35 and z + wh + 0.25 <= lift + level for z in sills):  # a storey set back on the roof
        low = s.get("sill_m", 0.9)
        wh = min(wh, level - low - 0.3)
        sills = [lift + low + k * h for k in range(max(1, int((level - low - wh - 0.3) / h) + 1))]
    ww = plan["window_w"]
    if gable and ww > 1.6:
        ww = 1.25
    centres = columns_of(length, s, gable)
    m = len(centres)
    if m > 1:
        ww = min(ww, (centres[1] - centres[0]) - 0.55)
    ww = min(ww, length - 0.7)
    if ww < 0.5 or length < 1.6:
        return out, hung
    if length < 3.2:
        ww = min(ww, 1.1)
    share = plan["flags"]
    n = len(sills)

    # entrances: in the middle, or beside the middle column of every flat
    door_at: list[float] = []
    if doors and at_ground:
        for k in range(doors):
            c = length * (k + 0.5) / doors
            if m > 1:
                near = min(centres, key=lambda x: abs(x - c))
                gaps = [(a + b) / 2 for a, b in zip(centres, centres[1:])]
                c = near if (m % 2 and doors == 1) else min(gaps, key=lambda x: abs(x - c))
            door_at.append(c)
    door = cfg["door"]
    grand = house.style in ("old", "civic")
    dw, dh = (door["old_width_m"], door["old_height_m"]) if grand else (door["width_m"], door["height_m"])
    dh = min(dh, wall.eave - 0.4 - max(ground, 0.0))
    stairs: list[float] = []
    if door_at and house.style == "mid" and n >= 3:
        st = cfg["stair"]
        on_axis = [c for c in door_at if any(abs(c - x) < 0.3 for x in centres)]
        wanted = st["odd_share"] if on_axis else st["even_share"]
        if chance(look, 11) < wanted and (on_axis or (m > 1 and centres[1] - centres[0] - ww > 1.35)):
            stairs = door_at
    for c in door_at:
        z0 = max(ground, 0.0) + 0.02
        rect = (c - dw / 2, c + dw / 2, z0, z0 + dh)
        if dh > 1.9 and fit(*rect):
            out.append(Opening("door_old" if grand else "door", *rect, 0, 0, trim=house.style in ("old", "civic", "mid") and share["surround"]))
            if share["canopy"]:
                hung.append({"unit": "canopy", "u": c, "v": z0 + dh + 0.18, "w": dw + 0.7, "h": 1.0, "tint": "canopy"})
    sw, sh_ = cfg["stair"]["window_m"]
    for c in stairs:
        for k in range(n - 1):
            v0 = sills[k] + h / 2 - lift + 0.1
            if v0 > max(ground, 0.0) + dh + 0.4 and fit(c - sw / 2, c + sw / 2, v0, v0 + sh_):
                out.append(Opening("stair", c - sw / 2, c + sw / 2, v0, v0 + sh_, k, 99, trim=share["surround"]))

    def clear(u0: float, u1: float, v0: float, v1: float, gap: float = 0.12) -> bool:
        return not any(o.u0 - gap < u1 and u0 < o.u1 + gap and o.v0 - gap < v1 and v0 < o.v1 + gap for o in out)

    balcony = set()
    b = cfg["balcony"]
    if share["balcony"] and rear and not gable and n >= b["min_storeys"] and length >= b["min_wall_m"] and at_ground and m >= 2:
        balcony = {k for k in range(m) if k % 4 in (1, 2)} if m >= 4 else {m // 2}
    attic = [sills[-1] + h] if gable and house.style in ("house", "mid", "old", "civic") else []
    for k, sill in enumerate(sills + attic):
        v = sill - lift
        is_attic = k >= n
        if v < 0.35 or (at_ground and v < ground + 0.35):
            continue
        if k == 0 and shop and at_ground and n > 1:
            sc = cfg["shop"]
            bay = (centres[1] - centres[0]) if m > 1 else length - 0.8
            half = min(bay - sc["pier_m"], 4.0) / 2
            z0 = max(ground, 0.0) + sc["bottom_m"]
            z1 = min(plan["shop_top"] - lift, z0 + 2.9)
            for j, c in enumerate(centres):
                if half > 0.5 and z1 - z0 > 1.5 and fit(c - half, c + half, z0, z1) and clear(c - half, c + half, z0, z1):
                    out.append(Opening("shop", c - half, c + half, z0, z1, 0, j))
                    if share["awning"]:
                        hung.append({"unit": "awning", "u": c, "v": z1 + 0.05, "w": 2 * half, "h": 1.0, "tint": "awning"})
            if any(o.pane == "shop" for o in out):
                hung.append({"unit": "sign", "v": z1 + 0.08, "u0": min(o.u0 for o in out if o.pane == "shop"), "u1": max(o.u1 for o in out if o.pane == "shop")})
                continue
        cols = centres
        if is_attic:
            cols = [length / 2] if m == 1 or length < 8 else [length / 2 - 1.45, length / 2 + 1.45]
        for j, c in enumerate(cols):
            if stairs and any(abs(c - x) < 0.3 for x in stairs):
                continue
            w, hh, v0, pane = ww, wh, v, None
            if is_attic:
                w, hh = min(ww, 1.1), min(wh, 1.25)
            elif j in balcony and k >= 1:
                w, hh, v0, pane = 1.5, min(2.12, h - 0.45), v - 0.82, "french"
            rect = (c - w / 2, c + w / 2, v0, v0 + hh)
            if not (fit(*rect) and clear(*rect)):
                continue
            pane = pane or pane_of(w, hh, house.style)
            plain = pane == "french" or is_attic
            out.append(Opening(pane, *rect, k, j, trim=share["surround"], hood=share["hood"] and k in (1, 2) and not plain,
                               shutters=share["shutters"] and not plain and pane in ("casement1", "casement2")))
            if pane == "french" and share["balcony"]:
                bw = min(plan["balcony_w"], (centres[1] - centres[0]) - 0.15 if m > 1 else 3.0)
                hung.append({"unit": plan["balcony_unit"], "u": c, "v": v0 - 0.04, "w": bw, "h": 1.0, "depth": plan["balcony_d"], "tint": "parapet"})
    if share["cellar"] and at_ground and sills and sills[0] - lift - ground > 1.25 and not shop:
        ce = cfg["cellar"]
        for j, c in enumerate(centres):
            z0 = max(ground, 0.0) + ce["bottom_m"]
            rect = (c - ce["width_m"] / 2, c + ce["width_m"] / 2, z0, z0 + ce["height_m"])
            if fit(*rect) and clear(*rect, 0.25):
                out.append(Opening("cellar", *rect, -1, j))
    return out, hung


def shape_of(house: House, cfg: dict, shops: bool) -> dict:
    """What the layout of all walls of a house shares, drawn from the seed of its row: rows, sizes, which parts it has."""
    s, look = cfg["styles"][house.style], house.look
    plan: dict = {"sills": [], "storey": 3.0, "window_h": 1.4, "window_w": 1.2, "shop_top": 3.4, "terrain": 0.0}
    share = s.get("share", {})
    flags = {k: chance(look, 20 + i) < share.get(k, 0.0) for i, k in enumerate(("surround", "shutters", "dormer", "rooflight", "balcony", "canopy", "cornice", "cellar", "chimney"))}
    flags["hood"] = house.style == "old" and chance(look, 31) < 0.45
    flags["awning"] = chance(look, 32) < cfg["shop"]["awning_share"]
    if house.style not in ("shed", "church", "open"):
        plan["sills"], plan["storey"], plan["window_h"] = sills_of(house, cfg, shops)
        plan["window_w"] = between(look, 2, s["window_w_m"])
        if house.style == "mid" and chance(look, 3) < cfg["wide_share"]:
            plan["window_w"] = between(look, 4, cfg["wide_w_m"])
        plan["shop_top"] = min(plan["sills"][1] - 1.35, 3.6) if len(plan["sills"]) > 1 else 3.2
    b = cfg["balcony"]
    plan.update(flags=flags, balcony_w=between(look, 5, b["width_m"]), balcony_d=between(look, 6, b["depth_m"]),
                balcony_unit="balcony_bars" if chance(look, 7) < 0.4 else "balcony")
    return plan


def ruled(house: House, x: Face, fit: Fit, plan: dict, cfg: dict, entrance: Side | None, shop: bool) -> tuple[list[Opening], list[dict]]:
    """The openings and hung parts of a wall by rule: none on a wall to a neighbour, none behind what stands before it."""
    if x.party:
        return [], []
    w, main = x.wall, x.wall is entrance
    doors = max(1, round(w.length / cfg["door"]["spacing_m"])) if main and house.style in ("mid", "late", "old") else int(main)
    openings, hung = front(w, fit, house, cfg, {**plan, "terrain": max(0.0, x.ground - house.ground)}, w.origin[2] - house.ground, x.street, doors, shop,
                           (not x.street or house.style == "late") and not x.loggia, garage=main)
    if x.cover[1].any():
        openings = [o for o in openings if in_view(x.cover, o.u0, o.u1, o.v0)]
        hung = [p for p in hung if in_view(x.cover, *span(p), p["v"])]
    return openings, hung


def strip_width(area: float, around: float) -> float:
    """The width of the long rectangle with this area and circumference: how deep a strip is, also one that turns a corner."""
    return (around / 2 - math.sqrt(max(around * around / 4 - 4 * area, 0.0))) / 2


def outward(surfaces: list) -> list:
    """The survey's surfaces with their outlines counter-clockwise from outside; some buildings are delivered inside out."""
    volume = sum(float(s.exterior[0] @ newell(s.exterior)) + sum(float(r[0] @ newell(r)) for r in s.interiors) for s in _centred(surfaces))
    turn = -1 if volume < 0 else 1
    return [lod2.Surface(s.kind, s.exterior[::turn], [r[::turn] for r in s.interiors if len(r) >= 3]) for s in surfaces]


def house_of(b, tile: str, kind: str, area: float, ground: float, skirt: float, height: float, colour: np.ndarray, top: float = np.inf) -> House:
    """A building of the survey as the rules see it: each wall with its frame, the roofs, its eave and its style. `height` stands in for an eave where no
    wall has one; what begins above `top` is left out."""
    code = b.function or ""
    h, k = House(b.gml_id, tile, code, kind, b.roof_type or "", b.storeys_above_ground, ground, skirt, 0.0, area, colour), 0
    for s in outward(b.surfaces):
        if s.exterior[:, 2].min() > top - 0.05:
            continue  # a landmark stands there
        ring, holes = s.exterior, s.interiors
        if s.kind == "wall":
            w = wall_frame(b.gml_id, k, ring)
            k += 1
            if w is None:
                h.leftover.append((ring, holes))
            else:
                low, level = upper_edge(np.column_stack([(ring[:, :2] - w.origin[:2]) @ w.u[:2], ring[:, 2] - w.origin[2]]))
                h.walls.append((Side(**{**vars(w), "eave": low if low > 1.0 else w.eave}, level=level), ring, holes))
        elif s.kind == "roof":
            h.roofs.append((ring, holes))
    h.eave = main_eave(h.walls, ground, height)
    h.style = "open" if code == ROOFED and h.eave >= 1.9 else style_of(h.kind, h.roof_type, h.storeys, h.eave, h.area)
    return h


def covers(walls: list, fps: list, owners: list, tops: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """How high every wall is hidden along its length: (metres along it, metres over its foot), one place every 80 cm. A house of its own hides all
    of it, an annex up to its roof, a roof on posts nothing."""
    at = [np.linspace(0, w.length, max(1, round(w.length / 0.8)) + 1) for w in walls]
    at = [(u[:-1] + u[1:]) / 2 for u in at]
    which = np.repeat(np.arange(len(walls)), [len(u) for u in at])
    if not len(which):
        return []
    along = np.concatenate(at)
    foot, u, n = (np.array([getattr(w, k) for w in walls]) for k in ("origin", "u", "n"))
    probe, fp = shapely.STRtree(fps).query(shapely.points((foot[which] + along[:, None] * u[which] + 0.5 * n[which])[:, :2]), predicate="within")
    names, own = np.array(owners), np.array([w.building for w in walls])
    other = names[fp] != own[which[probe]]
    probe, fp = probe[other], fp[other]
    over = tops[fp] - foot[which[probe], 2]
    high = np.zeros(len(which))
    np.maximum.at(high, probe, np.where(over < ANNEX, np.where(over > 0.3, over + 0.15, 0.0), np.inf))
    return list(zip(at, np.split(high, np.cumsum([len(u) for u in at])[:-1])))


def behind_galleries(middle: np.ndarray, walls: list, fps: list, tops: np.ndarray) -> set[int]:
    """The walls, by their place in `walls`, that a stack of balconies stands before. `middle`: a point 0.3 m before the middle of each."""
    galleries = [i for i in range(len(fps)) if tops[i] == -np.inf and strip_width(fps[i].area, fps[i].length) <= GALLERY]
    if not walls or not galleries:
        return set()
    before = shapely.STRtree([fps[i] for i in galleries])
    return set(before.query(shapely.points(middle[:, :2] + 0.4 * np.array([w.n[:2] for w in walls])), predicate="intersects")[0].tolist())


def in_view(cover: tuple, u0: float, u1: float, v0: float) -> bool:
    """Whether nothing stands before the piece of a wall from u0 to u1 above v0."""
    u, high = cover
    return not (high[(u > u0 - 0.35) & (u < u1 + 0.35)] > v0).any()


def _centred(surfaces: list) -> list:
    """The same surfaces around their first point: a signed volume in map coordinates loses its digits."""
    if not surfaces:
        return []
    o = surfaces[0].exterior[0]
    return [lod2.Surface(s.kind, s.exterior - o, [r - o for r in s.interiors]) for s in surfaces]


def clean(openings: list[Opening], fit: Fit) -> list[Opening]:
    """Read openings that fit their wall and do not overlap: a list may name a door and the pane beside it as two parts."""
    kept: list[Opening] = []
    for o in sorted(openings, key=lambda o: -(o.u1 - o.u0) * (o.v1 - o.v0)):
        o.u0, o.u1 = max(o.u0, 0.1), min(o.u1, fit.length - 0.1)
        o.v0 = max(o.v0, 0.03)
        if o.u1 - o.u0 < 0.3 or (fit.box and o.v1 > fit.eave - 0.08) or (not fit.box and not fit(o.u0, o.u1, o.v0, o.v1)):
            continue
        if all(o.u1 + 0.03 <= k.u0 or k.u1 + 0.03 <= o.u0 or o.v1 + 0.03 <= k.v0 or k.v1 + 0.03 <= o.v0 for k in kept):
            kept.append(o)
    return kept


def span(part: dict) -> tuple[float, float]:
    """From where to where along its wall a hung part reaches."""
    return part.get("u0", part.get("u", 0) - part.get("w", 0) / 2), part.get("u1", part.get("u", 0) + part.get("w", 0) / 2)
