"""Repeatable chance: the same house comes out the same in every run."""

import functools
import hashlib
import numpy as np
import yaml
from pathlib import Path


def load_config(name: str) -> dict:
    """The numbers of config/<name>.yaml."""
    with open(Path(__file__).parent / "config" / f"{name}.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@functools.lru_cache(maxsize=4096)
def _linear(hex_colour: str) -> tuple:
    c = np.array([int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return tuple(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4))


def linear(hex_colour: str) -> np.ndarray:
    return np.array(_linear(hex_colour))


@functools.lru_cache(maxsize=65536)
def seed_of(text: str) -> int:
    return int.from_bytes(hashlib.sha1(text.encode()).digest()[:8], "big")


def chance(seed: int, salt: int) -> float:
    """A repeatable number in [0, 1) for a seed and a purpose (splitmix64)."""
    z = (seed + (salt + 1) * 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return (z ^ (z >> 31)) / 2 ** 64


def between(seed: int, salt: int, pair) -> float:
    return pair[0] + (pair[1] - pair[0]) * chance(seed, salt)


Block = object  # anything with `features` (points, lines), `houses` (outlines) and `height` (of the ground at points)
