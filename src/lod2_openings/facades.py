"""Walls in frames of their own, and the class of a building by its function in the survey."""

import numpy as np
import yaml
from dataclasses import dataclass
from pathlib import Path

from .buildings import newell

UP = np.array([0.0, 0.0, 1.0])


def load_rules() -> dict:
    """The numbers of config/facades.yaml."""
    with open(Path(__file__).parent / "config" / "facades.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def building_class(code: str | None, cfg: dict) -> tuple[str, dict]:
    """Class name and parameters for an AdV function code: the longest matching prefix wins."""
    best, best_len = "default", -1
    for name, c in cfg["classes"].items():
        for prefix in c.get("codes", []):
            if code and code.startswith(prefix) and len(prefix) > best_len:
                best, best_len = name, len(prefix)
    return best, cfg["classes"][best]


@dataclass
class Wall:
    building: str
    index: int
    origin: np.ndarray  # (3,) E, N, H of the base line at u = 0
    u: np.ndarray  # (3,) horizontal unit vector along the wall, to the right of a viewer facing it
    n: np.ndarray  # (3,) horizontal outward unit normal
    length: float
    eave: float  # height of the lowest top vertex above the base: windows stay below it
    top: float  # highest vertex above the base

    def world(self, u: np.ndarray, v: np.ndarray, out: float = 0.0) -> np.ndarray:
        """ENU points of wall coordinates, `out` metres in front of the wall plane."""
        u, v = np.asarray(u, float), np.asarray(v, float)
        return self.origin + np.multiply.outer(u, self.u) + np.multiply.outer(v, UP) + out * self.n


def wall_frame(building: str, index: int, ring: np.ndarray, min_vertical: float = 0.95) -> Wall | None:
    """Frame of a wall ring (outward by its winding), or None if it is not vertical enough to carry windows."""
    a = newell(ring)
    area = np.linalg.norm(a)
    if area < 1e-6 or np.linalg.norm(a[:2]) < min_vertical * area:
        return None
    n = np.array([a[0], a[1], 0.0]) / np.linalg.norm(a[:2])
    u = np.cross(-n, UP)
    along = (ring[:, :2] - ring[0, :2]) @ u[:2]
    base = float(ring[:, 2].min())
    v = ring[:, 2] - base
    high = v[v > 1.0]
    if not len(high):
        return None
    origin = np.array([*(ring[0, :2] + along.min() * u[:2]), base])
    return Wall(building, index, origin, u, n, float(along.max() - along.min()), float(high.min()), float(v.max()))
