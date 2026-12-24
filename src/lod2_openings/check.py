"""Are the exported bodies valid? A check of its own on every body, and the two established ones where they are at hand: cjval (the file against the CityJSON
schemas) and val3dity (every Solid against ISO 19107)."""

import json
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from .cityjson import bare, write

FLAT = 0.01  # metres a corner may lie off the plane of its face: the tolerance of val3dity


def area_vector(p: np.ndarray) -> np.ndarray:
    q = np.roll(p, -1, axis=0)
    return 0.5 * np.cross(p, q).sum(0)


def faults(solid: dict, corners: np.ndarray) -> list[str]:
    """What is wrong with a body: edges that do not meet exactly one other the opposite way, faces that are not flat, openings that do not fill a hole of
    their wall or look the other way, a body turned inside out."""
    out, edges, volume = [], Counter(), 0.0
    (faces,), (values,), kinds = solid["boundaries"], solid["semantics"]["values"], solid["semantics"]["surfaces"]
    zero, holes, normal = corners[faces[0][0][0]], {}, {}
    for face, v in zip(faces, values):
        a = sum(area_vector(corners[r] - zero) for r in face)
        size = np.linalg.norm(a)
        if size < 1e-9:
            out.append("face without area")
            continue
        normal[v] = a / size
        off = np.concatenate([corners[r] for r in face]) @ normal[v]
        if np.ptp(off) > 2 * FLAT:
            out.append("face not flat")
        volume += float((corners[face[0][0]] - zero) @ a) / 3
        holes[v] = {frozenset(r) for r in face[1:]}
        for r in face:
            if len(set(r)) != len(r):
                out.append("ring touches itself")
            edges.update(zip(r, r[1:] + r[:1]))
    if any(n != 1 or edges.get((b, a)) != 1 for (a, b), n in edges.items()):
        out.append("not closed")
    if volume <= 0:
        out.append("inside out")
    for face, v in zip(faces, values):
        wall = kinds[v].get("parent")
        if wall is not None and (frozenset(face[0]) not in holes.get(wall, ()) or v not in kinds[wall]["children"] or v in normal and normal[v] @ normal[wall] < 0.999):
            out.append("opening beside its hole")
    return sorted(set(out))


def summary(doc: dict) -> dict:
    corners = np.array(doc["vertices"], float) * doc["transform"]["scale"]
    bodies = {g: faults(o["geometry"][0], corners) for g, o in doc["CityObjects"].items()}
    openings = Counter((k["type"], k["kind"], k["source"], k["confidence"]) for o in doc["CityObjects"].values() for k in o["geometry"][0]["semantics"]["surfaces"] if "parent" in k)
    return {"buildings": len(bodies), "valid": sum(not f for f in bodies.values()), "faults": dict(Counter(x for f in bodies.values() for x in f)),
            "with_faults": {g: f for g, f in bodies.items() if f}, "openings": sum(openings.values()),
            "openings_by_kind": [{"type": t, "kind": k, "source": s, "confidence": c, "count": n} for (t, k, s, c), n in sorted(openings.items())]}


def schema(path: Path) -> dict | None:
    """cjval's verdict; None where the package `cjvalpy` is not installed."""
    try:
        import cjvalpy
    except ImportError:
        return None
    v = cjvalpy.CJValidator([path.read_text(encoding="utf-8")])
    return {"valid": v.validate(), "report": v.get_report()}


def verdict(report: dict) -> dict:
    """What a report of val3dity says, by building. Its versions up to 2.4 hang the errors on the bodies (`primitives`), the later ones on the building."""
    wrong = {f["id"]: sorted({e["code"] for part in (f, *f.get("primitives", ())) for e in part["errors"]}) for f in report["features"] if not f["validity"]}
    return {"program": f"val3dity {report.get('val3dity_version', '')}".strip(), "buildings": len(report["features"]), "valid": len(report["features"]) - len(wrong),
            "codes": dict(sorted(Counter(str(c) for w in wrong.values() for c in w).items())), "wrong": wrong}


def iso19107(path: Path, program: str = "val3dity") -> dict | None:
    """val3dity's verdict on every Solid: how many are valid, and the codes of what is wrong; None where the program is not at hand."""
    found = shutil.which(program)
    if not found:
        return None
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.json"
        said = subprocess.run([found, "--report", str(report), str(path)], capture_output=True, text=True, check=False).stdout
        if not report.is_file():
            raise RuntimeError(f"val3dity left no report: {said[-600:]}")
        return verdict(json.loads(report.read_text(encoding="utf-8")))


def check(path: Path, val3dity: str = "val3dity") -> dict:
    """All three on a file, and val3dity once more on the same bodies without their openings: a fault that is there too is the survey's."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = {"path": path.as_posix(), "bytes": path.stat().st_size, "own": summary(doc), "cjval": schema(path), "val3dity": iso19107(path, val3dity)}
    if out["val3dity"]:
        with tempfile.TemporaryDirectory() as folder:
            plain = Path(folder) / re.sub(r"\W", "_", path.stem)
            write(plain.with_suffix(".city.json"), bare(doc))
            before = iso19107(plain.with_suffix(".city.json"), val3dity)
        out["val3dity_without_openings"] = before
        out["made_wrong_by_openings"] = sorted(set(out["val3dity"]["wrong"]) - set(before["wrong"]))
    return out
