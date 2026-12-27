"""Local-only survey data validation, inventory, and offline review page builder."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path

PROVENANCE = {"confirmed", "candidate", "unverified", "synthetic"}
MEDIA = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff", ".mp4", ".mov", ".mkv", ".avi"}

def loads(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def number(value, where, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"{where}: expected finite {'positive ' if positive else ''}number")
    return value

def label(node, key):
    value = node.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing nonempty {key}")

def location(node, width, depth, where):
    x, z = (number(node.get(k), f"{where}.{k}") for k in ("x", "z"))
    if not (0 <= x <= width and 0 <= z <= depth):
        raise ValueError(f"{where}: outside plan!")
    if node.get("provenance") not in PROVENANCE:
        raise ValueError(f"{where}: invalid provenance")
    return x, z

def validate(data):
    label(data, "name")
    bounds = data.get("bounds", {})
    width, depth = (number(bounds.get(k), k, True) for k in ("width", "depth"))
    if not isinstance(data.get("objects"), list) or not isinstance(data.get("routes"), list) or not data["routes"]:
        raise ValueError("Expected objects list and nonempty routes list")
    for idx, obj in enumerate(data["objects"]):
        where = f"object {idx}"
        label(obj, "label")
        x, z = location(obj, width, depth, where)
        w, d, h = (number(obj.get(k), f"{where}.{k}", True) for k in ("w", "d", "h"))
        if x+w > width or z+d > depth:
            raise ValueError(f"{where}: block outside plan")
    for route in data["routes"]:
        label(route, "name")
        label(route, "vehicle")
        steps = route.get("steps")
        if not isinstance(steps, list) or len(steps) < 2:
            raise ValueError("Route needs two or more steps")
        for idx, step in enumerate(steps):
            location(step, width, depth, f"step {idx}")
            label(step, "landmark"); label(step, "action")
            if "requires_release" in step and not isinstance(step["requires_release"], bool):
                raise ValueError("requires_release must be boolean")
    return data

def build(source, out):
    data = validate(loads(source))
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    Path(out).write_text(template.replace("/*__LAYOUT__*/", payload), encoding="utf-8")
    return out

def inventory(folder, out):
    root = Path(folder).resolve()
    if not root.is_dir():
        raise ValueError("Input must be a directory")
    records = []
    for path in sorted(root.rglob("*"), key=lambda p: p.as_posix().casefold()):
        if path.is_file() and not path.is_symlink() and path.suffix.lower() in MEDIA:
            hasher = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(block)
            records.append({"relative_path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size, "sha256": hasher.hexdigest()})
    result = {"schema": 1, "media_count": len(records), "files": records}
    Path(out).write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "build", "inventory", "calibrate", "dxf-audit", "route-compare", "dxf-doors", "geometry-qc"):
        p = sub.add_parser(name); p.add_argument("input", type=Path)
        if name != "validate": p.add_argument("--out", type=Path, required=True)
        if name == "dxf-doors": p.add_argument("--selection", type=Path, required=True)
        if name == "geometry-qc":
            p.add_argument("--expected-images", type=int)
            p.add_argument("--reference", type=Path)
    a = parser.parse_args()
    if a.cmd == "validate": validate(loads(a.input)); print("Layout valid")
    elif a.cmd == "build": build(a.input, a.out); print(f"Offline HTML: {a.out}")
    elif a.cmd == "inventory": print(f"Indexed {inventory(a.input, a.out)['media_count']} media files")
    else:
        if a.cmd == "calibrate":
            from calibration import fit
            result = fit(loads(a.input))
        elif a.cmd == "route-compare":
            from route_compare import compare
            result = compare(loads(a.input))
        elif a.cmd == "dxf-doors":
            from dxf_doors import inspect_doors
            result = inspect_doors(a.input, loads(a.selection))
        elif a.cmd == "geometry-qc":
            from geometry_qc import geometry_report
            result = geometry_report(a.input, a.expected_images, loads(a.reference) if a.reference else None)
        else:
            from dxf_audit import audit
            result = audit(a.input)
        a.out.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")
        print(f"Review report: {a.out}")
if __name__ == "__main__":
    main()
