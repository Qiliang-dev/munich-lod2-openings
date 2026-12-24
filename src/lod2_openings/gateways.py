"""Openings in the houses where a way of OpenStreetMap leads through them.

The survey's houses are closed blocks. Where the map takes a drive or a path through one (`tunnel=building_passage`) its walls get mouths: a short piece of
wall that the survey sets off over a mouth opens from end to end, a longer one as wide as the passage's other end or as its kind needs. `ways` finds what leads
through the houses, `meet` where each is entered and left, `through` the mouths. Widths and heights are in config/gateways.yaml."""

import functools
import itertools
import math
import numpy as np
import shapely
from collections import Counter, defaultdict
from scipy.spatial import cKDTree
from shapely.geometry.polygon import orient
from shapely.ops import substring
from types import SimpleNamespace
from typing import NamedTuple

from .buildings import newell
from .common import Block, linear, load_config

KINDS = {"car": ("service", "residential", "living_street", "unclassified", "tertiary", "secondary", "primary", "track", "road", "busway"),
         "foot": ("footway", "path", "steps", "pedestrian", "cycleway", "corridor", "bridleway")}
LINTEL = 0.3        # metres of wall left over an opening at the least
ONWARD = 8.0        # metres that the next way of the map is followed at the end of a passage, to the outer side of the wall
SHY = 1.5           # metres straight on in which the outer side of the wall is looked for where the map ends
PORCH = 1.0         # metres that a way goes on before a house where it leaves the roof without a wall over it
YARD = 3.0          # metres from the edge of the roof in which the house may have another wall before the open air
MOUND = 1.0         # metres that the terrain may rise over both ends of a way that joins two passages
SLIVER = 0.3        # metres: what is left between two ways that come together opens with them if it is narrower
BESIDE = 1.2        # metres that the map's line may miss the piece of wall set off for it
ASIDE = 2.0         # metres that such a piece must have at the least
SHORT = 1.0         # metres into a house that lead nowhere: the map's line ends a little too far
BODY = (0.8, 1.8)   # metres over the ground between which a wall stands in the way
WALL = 0.2          # metres that the house's outer walls are thick beside a hall: their windows and doors reach 0.14 m into it
CLEAR = {"foot": (0.6, 0.75, 0.9, 1.25, 1.8, 2.2), "car": (0.9, 1.8, 2.2, 2.6)}  # metres of width that a hall does not lose to them
SKIN = 0.03         # metres of the side walls before the outline of the house at the least, where a neighbour's wall may stand
LOW, HEAD = 1.9, 2.1  # metres over the ground: a wall that ends under the first is nothing to walk through; under a low eave the soffit goes down to the second
ALONE = 2.0         # metres that a piece of wall may be longer than the way is wide and open from end to end in any case: a longer one may be a narrow house's front
EDGE = 0.1          # share of such a longer piece at both its ends: a way that crosses it there has its mouth beside it
ALIKE = 0.6         # share of a piece's length that the one at the other end has at the least if it speaks for it
CORNER = (1.2, 1.6, 2.0, 2.5)  # metres before a front that is shorter than the way is wide: what stands there within its width opens too, up to the open air
CLOSE = 0.75        # metres beside a way that leads along the wall between two houses in which the second one opens as well
COURT = 3.0         # square metres of a house's ground without a roof over it that count: the survey gives some houses a court as well
HILL = 0.25         # metres that the terrain in a house may be off the way: over its straight line from mouth to mouth, and beside it as far as the hall is wide
STEEP = math.sin(math.radians(20))  # a way along a wall opens no more of it than one at this angle
ASKEW = 0.5         # sine of the angle to the wall under which a way runs along it rather than through it: no piece of it is its mouth


class Way(NamedTuple):
    """What leads through houses."""
    kind: str                         # tram, rail, car or foot
    line: np.ndarray                  # stations: E, N, height of the ground or of the rails' heads
    span: tuple                       # from where to where along it the map has it in a house
    high: float                       # metres from there to the soffit
    least: float                      # as low as the soffit may come under the windows of the next storey
    wide: float                       # metres between its walls where the survey sets off no piece
    arch: float = 0.0                 # metres of the height that are an arch
    joint: tuple = (0, 0)             # the place in the house where another one goes on at its start and end, 0 for none
    name: int = 0                     # number of the way in the map
    floor: str = ""                   # its surface in the map
    jambs: float = 0.0                # metres between the sides of its mouths as a photo shows them, 0 if none does
    link: bool = False                # whether the map has it between passages without calling it one


class Mouth(NamedTuple):
    """Where a way crosses the outline of a house: a line in plan, `lo` to `hi` metres from the crossing along `u`; `n` points out of the house."""
    wall: int
    at: np.ndarray
    u: np.ndarray
    n: np.ndarray
    lo: float
    hi: float

    @property
    def ends(self) -> np.ndarray:
        return self.at + np.outer((self.lo, self.hi), self.u)

    def slab(self, out: float, into: float) -> shapely.Polygon:
        """The ground close to it, so far before the wall and behind it."""
        a, b = self.ends
        return shapely.Polygon([a + out * self.n, b + out * self.n, b - into * self.n, a - into * self.n])


class Run(NamedTuple):
    """The course of a way through one house after the other without a gap: from where to where along it in which house, and what is at both ends: the
    open air ("out"), another passage ("on") or nothing ("shut")."""
    parts: list
    ends: tuple


class Stretch(NamedTuple):
    """The course of a way through one house: the ground it takes, wider than the house where it is cut off, its mouths, the ground under the roof, that
    of the neighbour which has a share of the same passage, and the ground where the way leaves the roof without a wall over it."""
    way: Way
    plan: shapely.Geometry
    mouths: list
    ground: float
    under: shapely.Geometry
    beyond: shapely.Geometry | None = None
    free: tuple = ()


class Gate(NamedTuple):
    """An opening from the ground up, in its wall's own coordinates; its upper edge is an arch of the height `arch`, or level."""
    u0: float
    u1: float
    top: float
    arch: float = 0.0

    def shuts_out(self, u0: float, u1: float, v: float) -> bool:
        """Whether what begins at a height `v` between two places along the wall would hang in it."""
        return u0 < self.u1 and u1 > self.u0 and v < self.top + 0.1

    def edge(self) -> np.ndarray:
        """Its upper edge from u0 to u1."""
        if not self.arch:
            return np.array([(self.u0, self.top), (self.u1, self.top)])
        a = np.linspace(math.pi, 0, 17)
        return np.column_stack([(self.u0 + self.u1) / 2 + (self.u1 - self.u0) / 2 * np.cos(a), self.top - self.arch + self.arch * np.sin(a)])

    def notch(self, rings: list) -> list:
        """The outlines of a wall without it: one, two where it goes up to the top, none where it takes all."""
        out = []
        for ring in rings:
            u, edge = ring[:, 0], self.edge()
            edge[0, 0] -= self.u0 - u.min() < 0.02
            edge[-1, 0] += u.max() - self.u1 < 0.02
            foot = ring[:, 1].min() - 1.0
            left = shapely.difference(shapely.make_valid(shapely.Polygon(ring)), shapely.Polygon([(edge[0, 0], foot), *edge, (edge[-1, 0], foot)]))
            out += [shapely.get_coordinates(p.exterior)[:-1] for p in shapely.get_parts(left) if p.geom_type == "Polygon" and p.area > 1e-3]
        return out


class Hall(NamedTuple):
    """What is seen inside: quads and level polygons that face who goes through, each with its colour, and the ground it covers."""
    quads: list
    soffits: list
    floor: shapely.Geometry
    level: float
    ways: list


@functools.lru_cache(1)
def numbers() -> dict:
    return load_config("gateways")


def at_street(tags: dict) -> bool:
    """Whether a way of the map lies at the level of the street, or has a part there."""
    try:
        return any(abs(float(v)) < 1 for v in str(tags.get("level", "0")).split(";"))
    except ValueError:
        return True


def number(text) -> float:
    try:
        return float(str(text).replace(",", ".").split()[0])
    except (ValueError, IndexError):
        return 0.0


def courses(block: Block) -> list:
    """Tracks of trams through houses: none in this release."""
    return []


def stations(xy: np.ndarray) -> np.ndarray:
    return np.r_[0.0, np.cumsum(np.hypot(*np.diff(xy[:, :2], axis=0).T))]


def onward(ends: np.ndarray, lines: list) -> dict[int, list]:
    """What goes on from each of some places along the lines of the map: (feature, its points from the place on)."""
    if not len(ends) or not lines:
        return {}
    start = np.r_[0, np.cumsum([len(f.xy) for f in lines])]
    far, at = cKDTree(ends).query(np.vstack([f.xy for f in lines]), distance_upper_bound=0.02)
    out = defaultdict(list)
    for j in np.flatnonzero(np.isfinite(far)):
        k = int(np.searchsorted(start, j, "right")) - 1
        i = j - start[k]
        out[int(at[j])] += [(lines[k], course) for course in (lines[k].xy[i:], lines[k].xy[i::-1]) if len(course) > 1]
    return out


def kind_of(tags: dict) -> str | None:
    """Whether a way of the map is for cars or on foot."""
    return next((k for k, names in KINDS.items() if tags.get("highway") in names), None)


def links(mine: list, lines: list, block: Block) -> list:
    """What the map has between passages that end in a house, and from one out of it, without calling it a passage: a path across a court that the survey
    has built over."""
    if not mine:
        return []
    node = lambda p: tuple(np.round(p, 2).tolist())  # noqa: E731
    ends, tree = {node(f.xy[e]) for f in mine for e in (0, -1)}, shapely.STRtree(block.houses)
    homes = shapely.union_all([tree.geometries[k] for k in np.unique(tree.query(shapely.points(sorted(ends)), predicate="within")[1])])
    passed = {id(f) for f in mine}
    free = [f for f in lines if id(f) not in passed and kind_of(f.tags) and f.tags["highway"] != "corridor" and not {"tunnel", "bridge", "conveying"} & set(f.tags)
            and f.tags.get("indoor", "no") == "no" and at_street(f.tags) and node(f.xy[0]) != node(f.xy[-1])]
    free = [free[k] for k in sorted(shapely.STRtree([shapely.LineString(f.xy) for f in free]).query(homes, predicate="intersects"))] if free and not homes.is_empty else []
    use, near, edges = Counter(node(p) for f in free for p in f.xy), homes.buffer(LINTEL), []  # (feature, its points, the places at both ends, metres in the house)
    for f in free:
        cut = [0, *(k for k in range(1, len(f.xy) - 1) if use[node(f.xy[k])] > 1 or node(f.xy[k]) in ends), len(f.xy) - 1]
        for xy in (f.xy[i:j + 1] for i, j in zip(cut, cut[1:])):
            line = shapely.LineString(xy)
            if near.covers(line):
                edges.append((f, xy, node(xy[0]), node(xy[-1]), line.length))
                continue
            for course in (xy, xy[::-1]):  # out of the house from either end
                line = shapely.LineString(course)
                first = next((p for p in shapely.get_parts(shapely.intersection(line, homes)) if p.length > LINTEL and p.distance(shapely.Point(course[0])) < 0.02), None)
                if first is not None:
                    edges.append((f, shapely.get_coordinates(substring(line, 0, first.length + 1.0)), node(course[0]), None, first.length))
    over = lambda xy: block.height(shapely.get_coordinates(shapely.segmentize(shapely.LineString(xy), 1.0)))  # noqa: E731
    edges = [e for e, z in ((e, over(e[1])) for e in edges) if z.max() < max(z[0], z[-1]) + MOUND]
    while True:  # neither what leads nowhere nor what no passage leads to
        degree = Counter(n for *_, a, b, _ in edges for n in (a, b))
        there = [e for e in edges if all(n is None or n in ends or degree[n] > 1 for n in e[2:4])]
        if len(there) == len(edges):
            break
        edges = there
    reached, grown = set(ends), True
    while grown:
        new = {n for *_, a, b, _ in edges if {a, b} & reached for n in (a, b) if n} - reached
        reached, grown = reached | new, bool(new)
    edges = [e for e in edges if {e[2], e[3]} & reached]
    return [SimpleNamespace(id=f.id, tags=f.tags, xy=xy, link=True) for f, xy, a, b, inside in edges
            if b or a not in ends or degree[a] > 1 or inside > ONWARD - 1.0]  # the others are the passage's own way to the outer side of the wall


def ways(block: Block, trams: bool = True, seen: bool | dict = True) -> list[Way]:
    """Everything the map takes through the houses of a block at the level of the street: tram and railway tracks, drives and paths. `seen`: with the
    heights and widths that the configuration has for single ones, or with these; without them only the map and the rule speak."""
    cfg = numbers()
    rule, single = cfg["kinds"], cfg["seen"] if seen is True else seen or {}
    out = [Way("tram", line, span, rule["tram"]["high_m"], rule["tram"]["high_m"], rule["tram"]["wide_m"]) for line, span in (courses(block) if trams else ())]
    lines = [f for f in block.features[1] if len(f.xy) > 1 and ("highway" in f.tags or f.tags.get("railway") == "rail")]
    kind = {id(f): "rail" if f.tags.get("railway") == "rail" else kind_of(f.tags) for f in lines if f.tags.get("tunnel") == "building_passage" and at_street(f.tags)}
    mine = [f for f in lines if kind.get(id(f))]
    if not mine:
        return out
    between = links([f for f in mine if kind[id(f)] != "rail"], [f for f in lines if "highway" in f.tags], block)
    kind |= {id(f): kind_of(f.tags) for f in between}
    mine += between
    ends, which = np.unique(np.round([f.xy[e] for f in mine for e in (0, -1)], 2), axis=0, return_inverse=True)
    goes_on, meets, which = onward(ends, lines), np.bincount(which.ravel()), which.reshape(-1, 2)
    for f, places in zip(mine, which):
        k, name = kind[id(f)], int(f.id.rsplit("/", 1)[-1])
        r, xy, joint, more = rule[k], f.xy, [], []
        for place, ahead in zip(places, (xy[0] - xy[1], xy[-1] - xy[-2])):
            next_ones = [(g, c) for g, c in goes_on.get(int(place), ()) if g is not f and (kind.get(id(g)) == "rail") == (k == "rail")]
            joint.append(int(place) + 1 if meets[place] > 1 or any(kind.get(id(g)) for g, _ in next_ones) else 0)
            ahead = ahead / max(np.hypot(*ahead), 1e-9)
            turn = lambda c: float((c[1] - c[0]) @ ahead) / max(np.hypot(*(c[1] - c[0])), 1e-9)  # noqa: B023, E731
            best = max((c for _, c in next_ones), key=turn, default=None)
            if joint[-1]:
                more.append(np.zeros((0, 2)))
            elif best is None or turn(best) < -0.2:  # the map ends here: perhaps just before the wall
                more.append((xy[-1] if len(more) else xy[0])[None] + SHY * ahead)
            else:
                more.append(shapely.get_coordinates(substring(shapely.LineString(best), 0, ONWARD))[1:])
        whole = np.vstack([more[0][::-1], xy, more[1]])
        s = stations(whole)
        at = np.unique(np.r_[s, np.arange(0, s[-1], 1.0)].round(3))
        line = np.column_stack([np.interp(at, s, whole[:, i]) for i in (0, 1)])
        known, sign = {k: v[name] for k, v in single.items() if name in v}, number(f.tags.get("maxheight"))
        high = known.get("high_m") or (sign + cfg["sign_m"] if 1.8 <= sign <= 6 else r["high_m"])
        width = number(f.tags.get("width"))
        wide = known.get("wide_m") or (min(max(width, 0.7 * r["wide_m"]), 9.0) if width else r["wide_m"])
        out.append(Way(k, np.column_stack([line, block.height(line)]), (s[len(more[0])], s[len(more[0]) + len(xy) - 1]), high, high if "high_m" in known else min(high, r["least_m"]), wide,
                       known.get("arch_m", 0.0), tuple(joint), name, f.tags.get("surface", ""), known.get("wide_m", 0.0), getattr(f, "link", False)))
    return out


def columns(ring_uv: np.ndarray, u: np.ndarray) -> np.ndarray:
    """From where to where the outline of a wall stands over places along it, its lowest stretch: (2, places); NaN where there is no wall."""
    a, b = ring_uv[:, None], np.concatenate([ring_uv[1:], ring_uv[:1]])[:, None]
    cut = (a[..., 0] <= u) != (b[..., 0] <= u)
    run = np.where(cut, b[..., 0] - a[..., 0], 1.0)
    return np.sort(np.where(cut, a[..., 1] + (u - a[..., 0]) / run * (b[..., 1] - a[..., 1]), np.nan), axis=0)[:2]


class Outline:
    """The walls of a house in plan."""

    def __init__(self, house) -> None:
        self.walls = [w for w, *_ in house.walls]
        self.a, self.u, self.n = (np.array([getattr(w, k)[:2] for w in self.walls]).reshape(-1, 2) for k in ("origin", "u", "n"))
        self.size = np.array([w.length for w in self.walls])
        self.rings = [np.column_stack([(r[:, :2] - w.origin[:2]) @ w.u[:2], r[:, 2]]) for w, r, *_ in house.walls]
        for w, ring in zip(self.walls, self.rings):  # those on the ground reach under it (`houses.dress`)
            ring[(ring[:, 1] <= house.ground + 0.02) & (w.origin[2] < house.ground + 1.0), 1] = house.skirt
        self.feet = shapely.linestrings(np.stack([self.a, self.a + self.size[:, None] * self.u], 1))

    def stands(self, k: int, u0: float, u1: float, ground: float) -> tuple[float, float]:
        """Foot and top of a wall between two places along it: the lowest top, over a foot in the way of who walks there if it has one."""
        foot, top = columns(self.rings[k], np.clip(np.linspace(u0, u1, 5) if u1 > u0 else np.array([u0]), 0.02, self.size[k] - 0.02))
        some = in_the_way((foot, top), ground)
        some = some if some.any() else np.isfinite(top)
        return (float(foot[some].min()), float(top[some].min())) if some.any() else (np.inf, -np.inf)

    def level_with(self, k: int, p: np.ndarray) -> list[tuple[int, float, float]]:
        """The walls in one line with a wall, that one among them: index, and from where to where they reach from a point on it."""
        same = np.flatnonzero((self.n @ self.n[k] > 0.995) & (np.abs(((self.a - p) * self.n).sum(1)) < 0.15))
        lo = (self.a[same] - p) @ self.u[k]
        return [(int(i), float(x), float(x + s)) for i, x, s in zip(same, lo, self.size[same])]

    def stacked(self, low: tuple, high: tuple) -> bool:
        """Whether a piece of wall (index, from, to, foot, top) carries another one."""
        (i, a, b, _, top), (k, c, d, foot, _) = low, high
        lo, hi = np.sort([(self.a[k] + v * self.u[k] - self.a[i]) @ self.u[i] for v in (c, d)])
        return abs(self.n[i] @ self.n[k]) > 0.995 and abs((self.a[k] - self.a[i]) @ self.n[i]) < 0.15 and lo < b and hi > a and abs(top - foot) < 0.3

    def mouth(self, p: np.ndarray, ahead: np.ndarray, ground: float, piece: tuple, alone: float, beside: float) -> tuple | None:
        """The wall that a way crosses at a point of the outline: its index, the piece the survey has set off for the mouth as places along it from
        there (None without one), and how far the front reaches both ways. `piece`: how short and how long such a piece may be, `alone`: how long
        without another one beside it, or if the way misses it, `beside`: by how much it may do so."""
        along = ((p - self.a) * self.u).sum(1)
        near = np.flatnonzero((np.abs(((p - self.a) * self.n).sum(1)) < 0.06) & (along > -0.06) & (along < self.size + 0.06))
        if not len(near):
            return None
        blocks = [in_the_way(self.stands(i, along[i], along[i], ground), ground) for i in near]
        k = int(max(zip(blocks, np.abs(self.n[near] @ ahead), near))[2])
        line = [x for x in self.level_with(k, p) if in_the_way(self.stands(x[0], 0, self.size[x[0]], ground), ground)] or [(k, -float(along[k]), float(self.size[k] - along[k]))]
        fit = [(max(lo, -hi, 0.0), i != k, hi - lo, lo, hi) for i, lo, hi in line
               if (piece[0] if i == k else max(piece[0], ASIDE)) <= hi - lo <= (piece[1] if i == k and any(min(abs(x - hi), abs(y - lo)) < 0.1 for _, x, y in line) else alone)]
        lo, hi = -float(along[k]), float(self.size[k] - along[k])
        for _ in line:
            for _, x, y in line:
                if x < hi + 0.05 and y > lo - 0.05:
                    lo, hi = min(lo, x), max(hi, y)
        best = min(fit, default=None)
        return k, (best[3:] if best and best[0] < beside and abs(self.n[k] @ ahead) > ASKEW else None), (lo, hi)


def in_the_way(stands: tuple, ground: float):
    return (stands[0] < ground + BODY[1]) & (stands[1] > ground + BODY[0])


def sides(u: np.ndarray, ahead: np.ndarray, lo: float, hi: float) -> tuple[float, float]:
    """How far a piece of wall reaches to the left and to the right of a way that crosses it."""
    t = float(u @ [-ahead[1], ahead[0]])
    return max(lo * t, hi * t), max(-lo * t, -hi * t)


def window(u: np.ndarray, ahead: np.ndarray, left: float, right: float, front: tuple) -> tuple[float, float]:
    """The part of a front that a way with so much room on both sides crosses; it leaves a pier at the corner if it can."""
    t = float(u @ [-ahead[1], ahead[0]])
    t = math.copysign(max(abs(t), STEEP), t)
    lo, hi = sorted((left / t, -right / t))
    lo, hi = min(lo, -0.4), max(hi, 0.4)
    (a, b), size = front, hi - lo
    if b - a < size + 2 * LINTEL:
        return front
    move = max(a + LINTEL - lo, 0.0) - max(hi - b + LINTEL, 0.0)
    return min(lo + move, max(a, -0.4)), max(hi + move, min(b, 0.4))


def indoors(ways: list[Way], plots: list) -> dict[int, list[Run]]:
    """Where each way is in a house on the passage the map gives it; what follows in the next house without a gap belongs to it. Beyond the passage the
    line only leads to the outer side of a wall: where it stays in a house, the passage ends where the map ends it. One that does so at both ends counts
    where another one leads to it."""
    lines, parts, out, inner = [shapely.LineString(w.line[:, :2]) for w in ways], defaultdict(list), {}, []
    for i, j in zip(*shapely.STRtree(plots).query(lines, predicate="intersects")) if ways and len(plots) else ():
        for p in shapely.get_parts(shapely.intersection(lines[i], plots[j])):
            if p.length > 0.05:
                a, b = sorted(lines[i].project(shapely.Point(q)) for q in (p.coords[0], p.coords[-1]))
                parts[int(i)].append((a, b, int(j)))
    for i, found in sorted(parts.items()):
        (a, b), size, runs = ways[i].span, lines[i].length, []
        for p in sorted(found):
            if runs and p[0] <= max(q[1] for q in runs[-1]) + LINTEL:
                runs[-1].append(p)
            else:
                runs.append([p])
        for run in runs:
            start, end = min(p[0] for p in run), max(p[1] for p in run)
            if min(end, b) - max(start, a) < LINTEL:
                continue
            ends = ["on" if inside and joint else "shut" if inside else "out" for inside, joint in zip((start < 0.02, end > size - 0.02), ways[i].joint)]
            start, end = a if ends[0] == "shut" else start, b if ends[1] == "shut" else end
            run = Run([(max(p[0], start), min(p[1], end), p[2]) for p in run if min(p[1], end) - max(p[0], start) > 0.05], tuple(ends))
            if "out" in ends or "on" in ends:
                out.setdefault(i, []).append(run)
            elif run.parts:
                inner.append((i, run))
    course = lambda i, run: substring(lines[i], run.parts[0][0], max(p[1] for p in run.parts))  # noqa: E731
    led = shapely.STRtree([course(i, run) for i, some in out.items() for run in some])
    for i, run in inner:
        if len(led.query(course(i, run), predicate="dwithin", distance=0.05)):
            out.setdefault(i, []).append(run)
    return {i: out[i] for i in sorted(out)}


def evened(ways: list[Way], runs: dict[int, list[Run]]) -> list[Way]:
    """The ways with their ground straight from mouth to mouth where the terrain holds a hill in a house; at a joint in the house it has the mean that its
    arms agree on, the nearer mouth counting more. What only joins passages keeps the terrain: it may cross an open court."""
    runs = {i: some for i, some in runs.items() if not ways[i].link}
    lines, places = {i: shapely.LineString(ways[i].line[:, :2]) for i in runs}, {}
    for i in runs:
        for k, joint in zip((0, -1), ways[i].joint):
            if joint:
                places[joint] = shapely.Point(ways[i].line[k, :2])
    names, arms = list(places), []  # (way, from, to, height or number of the joint at both ends)
    tree = shapely.STRtree([places[n] for n in names])
    for i, some in runs.items():
        s, z = stations(ways[i].line), ways[i].line[:, 2]
        height = lambda x: float(np.interp(x, s, z))  # noqa: B023, E731
        for run in some:
            start, end = run.parts[0][0], max(p[1] for p in run.parts)
            first, last = (min(height(x), height(x + out)) if kind == "out" else None for x, out, kind in ((start, -1.0, run.ends[0]), (end, 1.0, run.ends[1])))
            on = sorted((float(lines[i].project(places[names[k]])), int(k)) for k in tree.query(lines[i], predicate="dwithin", distance=0.05)) if names else []
            stops = [(start, first), *((x, k) for x, k in on if start + 0.02 < x < end - 0.02), (end, last)]
            for e, kind in ((0, run.ends[0]), (-1, run.ends[1])):
                if kind == "on":
                    stops[e] = (stops[e][0], names.index(ways[i].joint[e]))
            arms += [(i, a, b, u, v) for (a, u), (b, v) in zip(stops, stops[1:])]
    own = {joint: ways[i].line[k, 2] for i in runs for k, joint in zip((0, -1), ways[i].joint) if joint}
    grid, right = np.eye(len(names)) * 1e-6, 1e-6 * np.array([own[n] for n in names])  # one that leads nowhere has the terrain's height
    joint = lambda v: isinstance(v, int)  # noqa: E731
    for _, a, b, u, v in arms:
        share = 1.0 / max(b - a, 0.1)
        for here, there in ((u, v), (v, u)):
            if joint(here) and there is not None:
                grid[here, here] += share
                if joint(there):
                    grid[here, there] -= share
                else:
                    right[here] += share * there
    level = np.linalg.solve(grid, right) if names else right
    out = list(ways)
    for i, a, b, u, v in arms:
        u, v = (float(level[x]) if joint(x) else x for x in (u, v))
        u, v = v if u is None else u, u if v is None else v
        if u is None or ways[i].kind not in KINDS:
            continue
        s, line = stations(ways[i].line), out[i].line
        on = np.flatnonzero((s > a) & (s < b))
        straight = np.interp(s[on], (a, b), (u, v))
        if len(on) and (line[on, 2] - straight).max() > HILL:
            line = line.copy()
            line[on, 2] = np.minimum(line[on, 2], straight)
            out[i] = out[i]._replace(line=line)
    return out


def roofed(house, plot: shapely.Geometry) -> shapely.Geometry:
    """The ground of a house that has its roof over it."""
    faces = [shapely.Polygon(ring[:, :2]) for ring, _ in house.roofs if len(ring) > 2]
    roof = shapely.union_all([f if f.is_valid else f.buffer(0) for f in faces if f.area > 0.01])
    roof = roof.buffer(0.05, join_style="mitre").buffer(-0.05, join_style="mitre")
    court = shapely.difference(plot, roof).buffer(-0.25).buffer(0.25)
    if not faces or court.area < COURT:
        return plot
    return shapely.union_all([p for p in shapely.get_parts(shapely.intersection(plot, roof)) if p.geom_type == "Polygon"])


def lowest(house, room: shapely.Geometry) -> float:
    """The least height of a house's roofs over a piece of its ground."""
    low = np.inf
    for ring, _ in house.roofs:
        face, n = shapely.Polygon(ring[:, :2]), newell(ring)
        if face.area > 0.05 and shapely.intersects(face, room):
            xy = shapely.get_coordinates([p for p in shapely.get_parts(shapely.intersection(shapely.make_valid(face), room)) if p.area > 0.05])
            low = min(low, float((ring[0, 2] - (xy - ring[0, :2]) @ n[:2] / n[2]).min(initial=np.inf)))
    return low


def meet(houses: list, plots: list, ways: list[Way]) -> dict[str, list[Stretch]]:
    """The courses of the ways through each house, by its id. `plots`: the ground every house stands on."""
    rule, out = numbers()["kinds"], defaultdict(list)
    if not ways or not houses:
        return out
    near = np.unique(shapely.STRtree([shapely.LineString(w.line[:, :2]) for w in ways]).query(plots, predicate="dwithin", distance=CLOSE)[0])
    near = [int(j) for j in near if houses[j].style != "open"]  # a roof on posts is open as it is
    outlines, under = {j: Outline(houses[j]) for j in near}, {j: roofed(houses[j], plots[j]) for j in near}
    runs = {i: [Run([(a, b, near[k]) for a, b, k in run.parts], run.ends) for run in some] for i, some in indoors(ways, [under[j] for j in near]).items()}
    grounds = shapely.STRtree([under[j] for j in near])
    ways = evened(ways, runs)
    for i, run in ((i, run) for i, some in runs.items() for run in some):
        way, found = ways[i], run.parts
        line, s = shapely.LineString(way.line[:, :2]), stations(way.line)
        kind, first, last = rule[way.kind], found[0][0], max(p[1] for p in found)
        piece, alone = (kind["piece_m"], way.wide + ALONE) if not way.jambs else ((kind["piece_m"][0], 2 * way.jambs), 2 * way.jambs)  # an old gate is one long piece
        ground = lambda x: float(np.interp(x, s, way.line[:, 2]))  # noqa: B023, E731
        at = lambda x: np.array(line.interpolate(x).coords[0])  # noqa: B023, E731
        crossings, pieces = {}, []
        for s0, s1, j in found:
            plan = outlines[j]
            for x, step, end in ((s0, 0.3, x_is(s0, first, run.ends[0])), (s1, -0.3, x_is(s1, last, run.ends[1]))):
                p, ahead = at(x), (at(x + step) - at(x)) * np.sign(step)
                ahead = ahead / max(np.hypot(*ahead), 1e-9)
                between = any(k != j and min(abs(x - a), abs(x - b)) < LINTEL for a, b, k in found)  # two houses: their walls open at one place
                m = plan.mouth(p, ahead, ground(x), piece, alone, 0.1 if between else BESIDE) if end != "shut" else None
                if m and m[1] and way.jambs:
                    middle = sum(m[1]) / 2
                    m = m[0], (max(middle - way.jambs / 2, m[2][0]), min(middle + way.jambs / 2, m[2][1])), m[2]
                crossings[x, j] = (p, ahead, plan, m, end)
                if m and m[1]:
                    size = m[1][1] - m[1][0]
                    pieces.append(((x, j), size, size > way.wide + ALONE and min(-m[1][0], m[1][1]) < EDGE * size))
        known = []
        for key, size, doubtful in pieces:
            _, ahead, plan, m, _ = crossings[key]
            if doubtful and not any(s > ALIKE * size and not d for _, s, d in pieces):  # it is the front beside the mouth
                crossings[key] = (*crossings[key][:3], (m[0], None, m[2]), crossings[key][4])
            else:
                known.append((key[0], *sides(plan.u[m[0]], ahead, *m[1])))
        room = {}  # left and right of the way at each crossing
        for (x, j), (_, ahead, plan, m, _) in crossings.items():
            own = [k for k in known if k[0] == x]
            beside = min(own or known, key=lambda k: abs(k[0] - x), default=None)
            if beside and m and m[1]:
                room[x, j] = sides(plan.u[m[0]], ahead, *m[1])
            elif beside:  # as wide as there; its middle no further off than the map may be wrong
                w, c = beside[1] + beside[2], float(np.clip((beside[1] - beside[2]) / 2, -0.8, 0.8))
                room[x, j] = w / 2 + c, w / 2 - c
            else:
                room[x, j] = way.wide / 2, way.wide / 2
        for s0, s1, j in found:
            (p, ahead, plan, m0, end0), (q, behind, _, m1, end1) = crossings[s0, j], crossings[s1, j]
            shut = [m is not None and in_the_way(plan.stands(m[0], *2 * [float((c - plan.a[m[0]]) @ plan.u[m[0]])], ground(x)), ground(x)) for m, c, x in ((m0, p, s0), (m1, q, s1))]
            if not any(shut) and "on" not in (end0, end1) and (end0, end1) != ("shut", "shut") or "shut" in (end0, end1) and s1 - s0 < SHORT:
                continue
            bars, mouths, free, broad = [], [], [], False
            for x, c, d, m, end in ((s0, p, ahead, m0, end0), (s1, q, behind, m1, end1)):
                (left, right), onward_, across_ = room[x, j], d * (1 if x == s1 else -1), np.array([-d[1], d[0]])
                if m:
                    lo, hi = m[1] or window(plan.u[m[0]], d, left, right, m[2])
                    mouths.append(Mouth(m[0], c, plan.u[m[0]], plan.n[m[0]], lo, hi))
                    square = abs(float(plan.n[m[0]] @ d))
                    if m[1] or square > ASKEW and (hi - lo) * square > 0.75 * (left + right):
                        bars.append((x, mouths[-1].ends))
                    else:  # a front too short for it, or one it runs along: it opens round the corner
                        bar = lambda e: c + e * onward_ + np.outer((left, -right), across_)  # noqa: B023, E731
                        step = next((e for e in CORNER if not shapely.LineString(bar(e)).intersects(under[j])), CORNER[0]) if end == "out" else 0.0
                        broad, bars = True, bars + [(x + e * (1 if x == s1 else -1), bar(e)) for e in sorted({0.0, step})]
                else:  # it ends in the house, another one goes on there, or the roof ends without a wall
                    on = {"on": min(left, right, 1.5), "out": PORCH}.get(end, 0.0)
                    bars.append((x, c + on * onward_ + np.outer((left, -right), across_)))
                    if end == "out":
                        free.append(shapely.MultiPoint(np.vstack([bars[-1][1], bars[-1][1] - 2 * PORCH * onward_])).convex_hull)
                if end == "out":  # open ground of the house, and a wall before it
                    sign = 1 if x == s1 else -1
                    rest = shapely.intersection(substring(line, *sorted((x, float(np.clip(x + sign * YARD, 0.0, line.length))))), plots[j])
                    deep = max((r.length for r in shapely.get_parts(rest) if r.distance(shapely.Point(c)) < 0.02), default=0.0)
                    if LINTEL < deep < YARD - 0.05:
                        bars.append((x + sign * (deep + LINTEL), c + (deep + LINTEL) * onward_ + np.outer((left, -right), across_)))
            bend = shapely.get_coordinates(shapely.simplify(substring(line, s0, s1), 0.15))
            turns = stations(bend) + s0
            for k in range(1, len(bend) - 1):
                f = (turns[k] - s0) / max(s1 - s0, 1e-9)
                left, right = (np.array(room[s0, j]) * (1 - f) + np.array(room[s1, j]) * f)
                d0, d1 = ((bend[k + e] - bend[k + e - 1]) / max(np.hypot(*(bend[k + e] - bend[k + e - 1])), 1e-9) for e in (0, 1))
                d = (d0 + d1) / max(np.hypot(*(d0 + d1)), 1e-9)
                bars.append((turns[k], bend[k] + np.outer((left, -right), [-d[1], d[0]]) / max(float(d @ d0), 0.6)))
            bars.sort(key=lambda t: t[0])
            strip = shapely.union_all([shapely.MultiPoint(np.vstack([a[1], b[1]])).convex_hull for a, b in zip(bars, bars[1:])])
            high = max([ground(s0), ground(s1), *way.line[(s > s0) & (s < s1), 2]])
            course = substring(line, max(bars[0][0], 0.0), min(bars[-1][0], line.length))
            beside = [near[k] for k in grounds.query(course, predicate="dwithin", distance=CLOSE)] if broad else []
            beside = [k for k in beside if k != j and shapely.intersection(under[k], strip).area > 0.3]
            for k in (j, *beside):
                others = shapely.union_all([under[i] for i in (j, *beside) if i != k]) if beside else None
                out[houses[k].gid].append(Stretch(way, strip, mouths if k == j else [], high, under[k], others, tuple(free) if k == j else ()))
    return out


def x_is(x: float, end: float, kind: str) -> str:
    """What is at a place where a way enters or leaves a house: the outline, unless it is the end of the whole course."""
    return kind if abs(x - end) < 0.01 else "out"


def through(house, stretches: list[Stretch], sills: list = (), colour=None, plinth=None) -> tuple[dict[int, list[Gate]], list[Hall]]:
    """The openings of a house by the index of their wall, and what is seen inside. `sills`: the rows of its windows over its ground; `colour`, `plinth`:
    its plaster and the foot of its walls."""
    gates, halls = defaultdict(list), []
    if not stretches:
        return gates, halls
    look, outline, under = numbers()["look"], Outline(house), stretches[0].under
    edge = shapely.boundary(under).buffer(0.05)
    tree = shapely.STRtree([s.plan for s in stretches])
    group = list(range(len(stretches)))
    for i, j in sorted(zip(*map(np.ndarray.tolist, tree.query([s.plan for s in stretches], predicate="dwithin", distance=SLIVER)))):  # what lies together is one hall
        a, b = sorted((group[i], group[j]))
        group = [a if g == b else g for g in group]
    for g in sorted(set(group)):
        some = [s for s, k in zip(stretches, group) if k == g]
        whole = shapely.union_all([s.plan for s in some])
        some[0] = some[0]._replace(plan=shapely.union(some[0].plan, shapely.difference(whole.buffer(SLIVER / 2, join_style="mitre").buffer(-SLIVER / 2, join_style="mitre"), whole)))
        ground = max(s.ground for s in some)
        mouths, found = [m for s in some for m in s.mouths], []  # the walls over the way: index, from where to where along it, foot and top
        for m in mouths:
            for i, lo, hi in outline.level_with(m.wall, m.at):
                u0, u1 = max(m.lo, lo) - lo, min(m.hi, hi) - lo
                if u1 - u0 > 0.05:
                    found.append((i, u0, u1, *outline.stands(i, u0, u1, ground)))
        for s in some:  # walls inside the house, between its parts, and a corner of it in the middle of the way
            inner, line = s.plan.buffer(-0.05), shapely.LineString(s.way.line[:, :2])
            for i in np.flatnonzero(shapely.intersects(outline.feet, inner)):
                cut = shapely.intersection(outline.feet[i], s.plan)
                within = shapely.difference(cut, edge)
                if within.length < 0.2 and s.beyond is not None:  # the wall to the neighbour that has the other half of the passage
                    out = 0.15 * outline.n[i]
                    within = shapely.transform(shapely.intersection(shapely.transform(cut, lambda q: q + out), s.beyond), lambda q: q - out)  # noqa: B023
                if within.length < 0.2:
                    x = line.project(cut.centroid)
                    d = shapely.get_coordinates([line.interpolate(max(x - 0.3, 0.0)), line.interpolate(x + 0.3)])
                    d = (d[1] - d[0]) / max(np.hypot(*(d[1] - d[0])), 1e-9)
                    if cut.length < 0.2 or abs(d @ outline.n[i]) < 0.5 and not (outline.size[i] < 1.5 and cut.length > outline.size[i] - 0.1):
                        continue
                    within = cut
                along = (shapely.get_coordinates(within) - outline.a[i]) @ outline.u[i]
                u0, u1 = float(along.min()), float(along.max())
                if not any(k == i and a < u0 + 0.05 and b > u1 - 0.05 for k, a, b, *_ in found):
                    found.append((int(i), u0, u1, *outline.stands(i, u0, u1, ground)))
                    if in_the_way(found[-1][3:], ground):
                        mouths.append(Mouth(int(i), outline.a[i] + u0 * outline.u[i], outline.u[i], outline.n[i], 0.0, u1 - u0))
        over = [f[3] for f in found if BODY[1] <= f[3] - ground < np.inf]  # the survey itself ends these over the way
        found = [f for f in found if in_the_way(f[3:], ground)]
        tall = [f for f in found if f[4] > ground + LOW]
        found = tall + [f for f in found if f[4] <= ground + LOW and any(outline.stacked(f, t) for t in tall)]
        level = max(s.ground + s.way.high for s in some)
        row = min((house.ground + z for z in sills if house.ground + z > ground + 2.4), default=None)
        if row is not None:  # its next row of windows stays if there is room under it
            level = min(level, max(row - LINTEL, ground + max(s.way.least for s in some)))
        level = min([level, *(max(f[4] - LINTEL, min(f[4] - 0.05, ground + HEAD)) for f in tall), *over])
        roof = lowest(house, shapely.intersection(shapely.union_all([s.plan for s in some]), under.buffer(-0.1))) - 0.05
        if roof > ground + HEAD:  # a slope of the roof, or a low part of the house, comes down over the way
            level = min(level, roof)
        if not tall or level < ground + BODY[1]:
            continue
        arch, mine = max((s.way.arch for s in some), default=0.0), defaultdict(list)
        for i, u0, u1, *_ in sorted(found):
            v = level - outline.walls[i].origin[2]
            if mine[i] and u0 < mine[i][-1].u1 + SLIVER:
                u0, u1 = mine[i][-1].u0, max(mine[i].pop().u1, u1)
            mine[i].append(Gate(u0, u1, v, min(arch, (u1 - u0) * 0.8) if u1 - u0 > 1.0 else 0.0))
        for i, new in mine.items():
            gates[outline.walls[i].index] += new
        halls.append(hall(house, outline, some, mouths, mine, ground, level, look, colour, plinth))
    return gates, halls


def corners(mouths: list[Mouth], deep: float) -> list[shapely.Geometry]:
    """The ground behind the corners at which two open pieces of wall meet, as far in as `deep`: on a front that is bent inwards a wedge of wall stood there
    between the two."""
    out = []
    for a, b in itertools.combinations(mouths, 2):
        turn = float(a.n @ b.n)
        gap = np.hypot(*(a.ends[:, None] - b.ends[None]).transpose(2, 0, 1))
        if -0.5 < turn < 0.9999 and gap.min() < 0.05:
            i, k = np.unravel_index(gap.argmin(), gap.shape)
            at = (a.ends[i] + b.ends[k]) / 2
            out.append(shapely.MultiPoint(at - deep * np.array([[0.0, 0.0], a.n, (a.n + b.n) / (1 + turn), b.n])).convex_hull)
    return out


def hall(house, outline: Outline, some: list, mouths: list, gates: dict, ground: float, level: float, look: dict, colour, plinth) -> Hall:
    """Side walls, soffit and the inner sides of the arches of what leads through a house under one ceiling."""
    room, under = shapely.union_all([s.plan for s in some]), some[0].under
    room, rim = shapely.intersection(room, shapely.buffer(under, -SKIN, join_style="mitre")), shapely.boundary(under)
    drawn = shapely.union_all(outline.feet[shapely.covered_by(outline.feet, rim.buffer(0.15))])  # its outer walls stand a little beside its ground
    railway = any(s.way.kind in ("tram", "rail") for s in some)
    mouths = mouths + [Mouth(i, outline.a[i], outline.u[i], outline.n[i], g.u0, g.u1) for i, at in gates.items() for g in at]
    before, widths = [m.slab(1.0, 0.01) for m in mouths], {w for s in some for w in CLEAR.get(s.way.kind, ())}

    def between(thick: float) -> shapely.Geometry:
        """Its ground where the outer walls are so thick, open to their outer faces at the mouths."""
        deep = thick + SKIN + 0.01
        return shapely.union_all([shapely.difference(room, drawn.buffer(thick, cap_style="square")), *(shapely.intersection(m.slab(0.0, deep), under.buffer(0.15)) for m in mouths), *corners(mouths, deep)])

    def passable(ground: shapely.Geometry) -> list[int]:
        """Into how many pieces it falls, together with the open air before the mouths, for whom needs so much room."""
        return [sum(not p.is_empty for p in shapely.get_parts(shapely.union_all([ground, *before]).buffer(-w / 2))) for w in widths]

    usual = [] if railway else passable(between(SKIN))
    room = shapely.set_precision(between(next((t for t in (WALL, WALL / 2) if not railway and passable(between(t)) == usual), SKIN)), 0.001)
    parts = [p for p in shapely.get_parts(room) if p.geom_type == "Polygon" and p.area > 0.2]
    line = shapely.union_all([shapely.LineString(m.ends) for m in mouths]).buffer(0.012, cap_style="square")
    line = shapely.union_all([line, *(shapely.intersection(rim, zone).buffer(2 * SKIN) for s in some for zone in s.free)])
    tones = {k: linear(look["railway" if railway else "way"][k]) for k in ("side", "soffit")}
    if colour is not None and not railway:
        tones["side"] = look["way"]["own"] * colour + (1 - look["way"]["own"]) * tones["side"]
    foot = look["foot_m"] if plinth is not None and not railway else 0.0
    rows = [(house.skirt, ground + foot, plinth)] * bool(foot) + [(ground + foot if foot else house.skirt, level, tones["side"])]
    quads, soffits = [], []
    for p in parts:
        p = orient(p)
        for ring in (p.exterior, *p.interiors):
            xy = shapely.get_coordinates(ring)
            a, b = xy[:-1], xy[1:]
            wall = ~shapely.contains_properly(line, shapely.linestrings(np.stack([a, b], 1))) if len(a) else np.zeros(0, bool)
            a, b = a[wall], b[wall]
            up = lambda q, z: np.column_stack([q, np.full(len(q), z)])  # noqa: E731
            quads += [(tone, np.stack([up(b, z0), up(a, z0), up(a, z1), up(b, z1)], 1)) for z0, z1, tone in rows if len(a)]
        turned = lambda ring: np.column_stack([shapely.get_coordinates(ring)[:-1][::-1], np.full(len(ring.coords) - 1, level)])  # noqa: B023, E731
        soffits.append((tones["soffit"], turned(p.exterior), [turned(r) for r in p.interiors]))
    back = look["arch_deep_m"]
    for i, at in gates.items():
        w = outline.walls[i]
        for g in at:
            if g.arch:
                e = g.edge()
                (u0, v0), (u1, v1), top = e[:-1].T, e[1:].T, np.full(len(e) - 1, g.top)
                pt = lambda u, v, d: w.world(u, v, d)  # noqa: B023, E731
                quads.append((tones["side"], np.stack([pt(u0, v0, -back), pt(u1, v1, -back), pt(u1, v1, 0.0), pt(u0, v0, 0.0)], 1)))
                quads.append((tones["side"], np.stack([pt(u1, v1, -back), pt(u0, v0, -back), pt(u0, top, -back), pt(u1, top, -back)], 1)))
    return Hall(quads, soffits, shapely.union_all(parts), level, [s.way for s in some])
