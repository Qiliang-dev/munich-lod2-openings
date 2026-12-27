"""Read-only review metrics for one COLMAP text model or ASCII PLY.

Formats: https://colmap.github.io/format.html and
https://sites.cc.gatech.edu/projects/large_models/ply.html
Native coordinates are not metric without independent evidence.
"""
from __future__ import annotations

import math
from pathlib import Path
import statistics


def _finite(value, label):
    n = float(value)
    if not math.isfinite(n):
        raise ValueError(f"{label}: non-finite value")
    return n


def _int(value, label, minimum=0):
    n = int(value)
    if n < minimum:
        raise ValueError(f"{label}: must be at least {minimum}")
    return n


def _summary(values):
    if not values:
        return None
    return {"count": len(values), "min": min(values), "max": max(values),
            "mean": statistics.fmean(values), "median": statistics.median(values)}


class _Bounds:
    def __init__(self):
        self.low = None
        self.high = None
        self.count = 0

    def add(self, xyz):
        if not all(math.isfinite(x) for x in xyz):
            return False
        if self.low is None:
            self.low, self.high = list(xyz), list(xyz)
        else:
            self.low = [min(a, b) for a, b in zip(self.low, xyz)]
            self.high = [max(a, b) for a, b in zip(self.high, xyz)]
        self.count += 1
        return True

    def report(self):
        if not self.count:
            return None
        return {"min_xyz": self.low, "max_xyz": self.high,
                "extent_xyz": [b-a for a, b in zip(self.low, self.high)]}


def scale_check(reference):
    """Estimate model scale from explicitly supplied independent measured distance(s).
    This is not a registration or metric accuracy certificate. Holdouts are never fit.
    """
    if reference is None:
        return {"status": "unknown", "metres_per_native_unit": None}
    if not isinstance(reference, dict):
        raise ValueError("Scale reference must be an object")
    def distance(row):
        if not isinstance(row, dict):
            raise ValueError("Scale reference row must be an object")
        label = row.get("id")
        evidence = row.get("evidence")
        if not isinstance(label, str) or not label.strip() or not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("Nonempty id and independent evidence required")
        p, q = row.get("start_xyz"), row.get("end_xyz")
        if any(not isinstance(v, list) or len(v) != 3 for v in (p, q)):
            raise ValueError("Scale reference requires two native XYZ points")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for xyz in (p, q) for v in xyz):
            raise ValueError("Reference XYZ coordinates must be numbers")
        native = math.dist([_finite(v, label) for v in p], [_finite(v, label) for v in q])
        measured = row.get("distance_m")
        if isinstance(measured, bool) or not isinstance(measured, (int, float)):
            raise ValueError("Measured reference distance must be numeric")
        measured = _finite(measured, label)
        if native <= 0 or not math.isfinite(native) or measured <= 0:
            raise ValueError("Distances must be finite and positive")
        return {"id": label, "evidence": evidence, "native_distance": native, "measured_m": measured}
    anchors = reference.get("anchors")
    holdout = reference.get("holdout", [])
    if not isinstance(anchors, list) or not anchors or not isinstance(holdout, list):
        raise ValueError("Use anchors list and optional holdout list")
    fit = [distance(row) for row in anchors]
    checks = [distance(row) for row in holdout]
    ids = [row["id"] for row in fit + checks]
    if len(set(ids)) != len(ids):
        raise ValueError("Scale reference IDs must be unique")
    # Through-origin least squares: measured distance = scale * native distance.
    # Normalize before computing to avoid overflow.
    maximum = max(r["native_distance"] for r in fit)
    ratios = [r["native_distance"]/maximum for r in fit]
    scale = (sum(x*r["measured_m"] for x, r in zip(ratios, fit))
             / sum(x*x for x in ratios)) / maximum
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Invalid scale estimate")
    for row in fit + checks:
        row["predicted_m"] = _finite(row["native_distance"]*scale, "Predicted distance")
        row["absolute_error_m"] = abs(row["predicted_m"]-row["measured_m"])
    return {"status": "estimated_with_holdout" if checks else "estimated_without_holdout",
            "metres_per_native_unit": scale, "fit": fit, "holdout": checks,
            "fit_absolute_error_m": _summary([r["absolute_error_m"] for r in fit]),
            "holdout_absolute_error_m": _summary([r["absolute_error_m"] for r in checks]),
            "warning": "Independent references and coordinates are user supplied; verify them. Scale only, not 3D alignment, completeness or clearance."}


def _records(path, keep_empty=False):
    with path.open(encoding="utf-8-sig") as file:
        for i, line in enumerate(file, 1):
            line = line.strip()
            if line.startswith("#") or (not line and not keep_empty):
                continue
            yield i, line


def colmap_report(path, expected_images=None, reference=None):
    """Inspect one text model; do not merge components or infer expected image count."""
    directory = Path(path)
    if not directory.is_dir():
        raise ValueError("COLMAP input must be a directory containing one text model")
    if expected_images is not None and (isinstance(expected_images, bool)
            or not isinstance(expected_images, int) or expected_images < 0):
        raise ValueError("Expected image count must be a nonnegative integer")
    for required in ("cameras.txt", "images.txt", "points3D.txt"):
        if not (directory / required).is_file():
            raise ValueError(f"Missing COLMAP text file: {required}. Export one model as text first.")

    cameras = set()
    for i, line in _records(directory / "cameras.txt"):
        fields = line.split()
        if len(fields) < 5:
            raise ValueError(f"cameras.txt:{i}: missing fields")
        cid = _int(fields[0], "camera ID", 1)
        if cid in cameras:
            raise ValueError(f"cameras.txt:{i}: duplicate ID")
        cameras.add(cid)
        _int(fields[2], "camera width", 1); _int(fields[3], "camera height", 1)
        for value in fields[4:]:
            _finite(value, "camera parameter")

    images = {}
    observations = {}
    nonunit_quaternions = 0
    rows = iter(_records(directory / "images.txt", keep_empty=True))
    for i, line in rows:
        if not line:  # standalone blank lines before pose are safe to skip
            continue
        fields = line.split(maxsplit=9)
        if len(fields) != 10 or not fields[9]:
            raise ValueError(f"images.txt:{i}: invalid pose record")
        iid = _int(fields[0], "image ID", 1)
        if iid in images:
            raise ValueError(f"images.txt:{i}: duplicate image ID")
        quaternion = [_finite(v, "quaternion") for v in fields[1:5]]
        norm = math.hypot(*quaternion)
        if norm <= 0 or not math.isfinite(norm):
            raise ValueError(f"images.txt:{i}: invalid quaternion")
        nonunit_quaternions += abs(norm-1) > 1e-5
        for value in fields[5:8]:
            _finite(value, "translation")
        if _int(fields[8], "camera ID", 1) not in cameras:
            raise ValueError(f"images.txt:{i}: unknown camera ID")
        try:
            oi, observation_line = next(rows)
        except StopIteration as exc:
            raise ValueError(f"images.txt:{i}: missing POINTS2D line (may be blank)") from exc
        values = observation_line.split()
        if len(values) % 3:
            raise ValueError(f"images.txt:{oi}: invalid POINTS2D triples")
        points = []
        for j in range(0, len(values), 3):
            _finite(values[j], "observation x")
            _finite(values[j+1], "observation y")
            pid = _int(values[j+2], "observed point ID", -1)
            if pid == 0:
                raise ValueError("Observed point ID 0 not supported")
            points.append(pid)
            if pid > 0:
                observations[iid, j//3] = pid
        images[iid] = len(points)

    bounds = _Bounds()
    errors, tracks = [], []
    point_ids, seen_observations = set(), set()
    track_mismatches = 0
    for i, line in _records(directory / "points3D.txt"):
        fields = line.split()
        if len(fields) < 8 or (len(fields)-8) % 2:
            raise ValueError(f"points3D.txt:{i}: malformed point/track")
        pid = _int(fields[0], "point ID", 1)
        if pid in point_ids:
            raise ValueError(f"points3D.txt:{i}: duplicate point ID")
        point_ids.add(pid)
        bounds.add([_finite(v, "point XYZ") for v in fields[1:4]])
        for color in fields[4:7]:
            if _int(color, "RGB") > 255:
                raise ValueError("RGB out of range")
        error = _finite(fields[7], "reprojection error")
        if error < 0:
            raise ValueError("Negative reprojection error")
        errors.append(error)
        tracks.append((len(fields)-8)//2)
        for j in range(8, len(fields), 2):
            key = (_int(fields[j], "track image ID", 1), _int(fields[j+1], "track feature index"))
            if key in seen_observations or observations.get(key) != pid:
                track_mismatches += 1
            seen_observations.add(key)
    unmatched = sum(key not in seen_observations or pid not in point_ids
                    for key, pid in observations.items())
    registered = len(images)
    if expected_images is not None and registered > expected_images:
        raise ValueError("Registered images exceed supplied expected image count")

    warnings = ["One model only; other components and unregistered views are not inspected.",
                "COLMAP stored point errors are pixels, not independently measured spatial errors.",
                "Model bounds are in native units; not evidence of coverage or clearance."]
    if nonunit_quaternions:
        warnings.append("Some quaternions are not unit length.")
    if track_mismatches or unmatched:
        warnings.append("Point tracks and image observations do not agree.")
    if not registered or not errors:
        warnings.append("Model has no registered images or no points.")
    return {"schema": 1, "kind": "colmap_text_qc", "camera_count": len(cameras),
            "registered_images": registered, "expected_images": expected_images,
            "registered_fraction": registered/expected_images if expected_images else None,
            "point_count": len(point_ids), "finite_xyz_count": bounds.count,
            "bounds_native": bounds.report(), "reprojection_error_px": _summary(errors),
            "track_length": _summary(tracks), "nonunit_quaternion_count": nonunit_quaternions,
            "track_mismatch_count": track_mismatches, "unmatched_observation_count": unmatched,
            "scale": scale_check(reference), "warnings": warnings}


_PLY_SCALARS = {"char", "uchar", "short", "ushort", "int", "uint", "float", "double",
                "int8", "uint8", "int16", "uint16", "int32", "uint32", "float32", "float64"}


def ply_report(path, reference=None):
    """Inspect the XYZ vertex section of ASCII PLY 1.0; no binary or mesh validation."""
    with Path(path).open("rb") as file:
        def line():
            raw = file.readline()
            if not raw:
                raise ValueError("Unexpected end of PLY")
            return raw.decode("ascii").strip()
        if line() != "ply":
            raise ValueError("Not a PLY file")
        if line() != "format ascii 1.0":
            raise ValueError("Only ASCII PLY 1.0 supported; export as ASCII without changing geometry")
        elements = {}
        props = []
        current = None
        while True:
            words = line().split()
            if not words or words[0] in {"comment", "obj_info"}:
                continue
            if words == ["end_header"]:
                break
            if words[0] == "element" and len(words) == 3:
                current = words[1]
                if current in elements:
                    raise ValueError("Duplicate PLY element")
                elements[current] = _int(words[2], "element count")
            elif words[0] == "property" and current is not None:
                if current == "vertex":
                    if len(words) != 3 or words[1] not in _PLY_SCALARS:
                        raise ValueError("Unsupported vertex property (list or unknown scalar)")
                    if words[2] in props:
                        raise ValueError("Duplicate vertex property")
                    props.append(words[2])
            else:
                raise ValueError("Malformed PLY header")
        if "vertex" not in elements or any(axis not in props for axis in ("x", "y", "z")):
            raise ValueError("Missing PLY vertices or XYZ properties")
        if next(iter(elements)) != "vertex":
            raise ValueError("PLY vertex must be first element for this conservative reader")
        indices = [props.index(axis) for axis in ("x", "y", "z")]
        bounds = _Bounds()
        for i in range(elements["vertex"]):
            fields = line().split()
            if len(fields) != len(props):
                raise ValueError(f"Vertex {i+1}: unexpected property count")
            bounds.add([float(fields[j]) for j in indices])
        # Do not silently accept additional rows when no other element declares data.
        if not any(count for name, count in elements.items() if name != "vertex"):
            if any(raw.strip() for raw in file):
                raise ValueError("Unexpected data after vertex section")
    return {"schema": 1, "kind": "ascii_ply_qc", "vertex_count": elements["vertex"],
            "finite_xyz_count": bounds.count, "nonfinite_xyz_count": elements["vertex"]-bounds.count,
            "bounds_native": bounds.report(), "other_elements_declared": {
                name: count for name, count in elements.items() if name != "vertex"},
            "scale": scale_check(reference),
            "warnings": ["Only vertex XYZ inspected; other vertex properties and mesh connectivity not validated.",
                         "Nonfinite vertices excluded from bounds.",
                         "Points alone cannot establish geometry completeness, real-world units, or clearance."]}


def geometry_report(path, expected_images=None, reference=None):
    """Dispatch to one model directory or .ply file."""
    path = Path(path)
    if path.is_dir():
        return colmap_report(path, expected_images, reference)
    if path.suffix.casefold() == ".ply":
        if expected_images is not None:
            raise ValueError("Expected image count is only supported for COLMAP")
        return ply_report(path, reference)
    raise ValueError("Provide one COLMAP text model directory or ASCII .ply file")
