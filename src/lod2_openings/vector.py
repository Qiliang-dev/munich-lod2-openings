"""Layers of vector files, by the names of their columns."""

import numpy as np
import pyogrio.raw


def read(path, **kwargs) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """A layer's columns by name and its geometries as WKB. Keyword arguments are pyogrio's: layer, columns, bbox, where.
    An unknown column raises KeyError at its use; `columns=[]` reads the geometries alone."""
    meta, _, geometry, columns = pyogrio.raw.read(path, **kwargs)
    return dict(zip(meta["fields"], columns)), geometry
