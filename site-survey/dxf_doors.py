"""Read selected 2D DXF opening spans and report their transformed plan geometry.

Nothing in a DXF label, insertion or line establishes actual clear width, height,
operation, or automation. Select a span explicitly from the drawing and verify
it in the field. This reader does not guess door geometry.
"""
from __future__ import annotations

import math
from pathlib import Path
from calibration import finite_xy

# DXF $INSUNITS codes: support the common industrial drawing units explicitly.
# Any other code is unsupported here, not necessarily invalid in DXF.
UNITS = {1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}
METRES = {"in": 0.0254, "ft": 0.3048, "mm": 0.001, "cm": 0.01, "m": 1.0}


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name}: expected a finite number")
    return float(value)


def _handle(value, name):
    if not isinstance(value, str) or not value or any(c not in "0123456789ABCDEF" for c in value.upper()):
        raise ValueError(f"{name}: expected a hexadecimal DXF entity handle")
    return value.upper()


def _xyz(point):
    values = tuple(float(v) for v in point)
    if len(values) != 3 or not all(math.isfinite(v) for v in values):
        raise ValueError("Invalid selected DXF coordinates")
    return values


def _span(doc, model, item):
    line_handle = _handle(item.get("line_handle"), "line_handle")
    insert_handle = item.get("insert_handle")
    if insert_handle is None:
        line = model.get(line_handle)
        if line is None or line.dxftype() != "LINE":
            raise ValueError(f"{line_handle}: selected entity must be a modelspace LINE")
        return line, [_xyz(line.dxf.start), _xyz(line.dxf.end)], None

    insert_handle = _handle(insert_handle, "insert_handle")
    insert = model.get(insert_handle)
    if insert is None or insert.dxftype() != "INSERT":
        raise ValueError(f"{insert_handle}: expected a modelspace INSERT")
    if insert.mcount != 1:
        raise ValueError("Array INSERT is ambiguous; select a specific opening in the source drawing")
    if tuple(insert.dxf.extrusion) != (0.0, 0.0, 1.0):
        raise ValueError("Tilted INSERT unsupported; use a planar drawing")
    block = insert.block()
    if block is None:
        raise ValueError("INSERT has no accessible block definition")
    line = next((e for e in block if e.dxf.handle == line_handle), None)
    if line is None or line.dxftype() != "LINE":
        raise ValueError("Selected span must be a direct LINE in the selected INSERT's block definition")
    scales = [float(insert.dxf.get(axis + "scale", 1.0)) for axis in ("x", "y", "z")]
    if not all(math.isfinite(v) and v != 0 for v in scales):
        raise ValueError("Invalid block scale")
    matrix = insert.matrix44()
    coords = [_xyz(matrix.transform(line.dxf.start)), _xyz(matrix.transform(line.dxf.end))]
    details = {
        "handle": insert_handle,
        "block_name": insert.dxf.name,
        "layer": insert.dxf.layer,
        "rotation_degrees": float(insert.dxf.rotation),
        "scale_xyz": scales,
        "block_units_code": int(block.block_record.dxf.get("units", 0)),
    }
    return line, coords, details


def inspect_doors(path, selection):
    """Report manually-selected span geometry; report no automatic door detection.

    Required selection keys: doors (list of id/line_handle[,insert_handle]),
    transform (rotation_degrees and translation_m [x,z]).
    Optional unit_override explicitly disambiguates a unitless/unsupported
    drawing; known units cannot be silently replaced.
    """
    try:
        import ezdxf
    except ImportError as exc:
        raise RuntimeError("Optional DXF reader missing; install requirements-dxf.txt in a private environment") from exc
    if not isinstance(selection, dict):
        raise ValueError("Selection must be an object")
    doc = ezdxf.readfile(Path(path))
    unit_code = int(doc.header.get("$INSUNITS", 0))
    header_unit = UNITS.get(unit_code)
    override = selection.get("unit_override")
    if override is not None and (not isinstance(override, str) or override not in METRES):
        raise ValueError("unit_override must be one of in, ft, mm, cm, m")
    if header_unit is None and override is None:
        raise ValueError(f"Unknown or unsupported $INSUNITS ({unit_code}); explicit unit_override is required")
    if header_unit is not None and override is not None and header_unit != override:
        raise ValueError(f"unit_override contradicts $INSUNITS ({header_unit}); verify and correct the source drawing")
    unit = header_unit or override
    factor = METRES[unit]
    tx = selection.get("transform")
    if not isinstance(tx, dict):
        raise ValueError("Explicit planar transform required (use 0 degrees / [0,0] for identity)")
    angle = _number(tx.get("rotation_degrees"), "rotation_degrees")
    offset = finite_xy(tx.get("translation_m"), "translation_m")
    radians = math.radians(angle)
    c, s = math.cos(radians), math.sin(radians)

    def convert(point):
        x, y = point[0] * factor, point[1] * factor
        return [c*x-s*y+offset[0], s*x+c*y+offset[1]]

    doors = selection.get("doors")
    if not isinstance(doors, list) or not doors:
        raise ValueError("A nonempty doors selection is required")
    model = {e.dxf.handle: e for e in doc.modelspace()}
    names, spans, reports = set(), set(), []
    for item in doors:
        if not isinstance(item, dict):
            raise ValueError("Each door selection must be an object")
        name = item.get("id")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Door IDs must be unique nonempty strings")
        names.add(name)
        line, coords, block = _span(doc, model, item)
        key = (block["handle"] if block else None, line.dxf.handle)
        if key in spans:
            raise ValueError("A selected opening span cannot be used twice")
        spans.add(key)
        # DXF XY is the plan plane; a span with elevation difference is not a
        # horizontal opening width. Absolute elevation is retained, not used.
        if abs(coords[0][2] - coords[1][2]) * factor > 1e-6:
            raise ValueError(f"{name}: span is not horizontal in DXF WCS")
        endpoints = [convert(p) for p in coords]
        width = math.dist(*endpoints)
        if not math.isfinite(width) or width <= 1e-9:
            raise ValueError(f"{name}: selected span is degenerate")
        reports.append({
            "id": name,
            "source": "manually_selected_dxf_span_line",
            "provenance": "candidate",
            "line_handle": line.dxf.handle,
            "line_layer": line.dxf.layer,
            "insert": block,
            "endpoints_wcs_dxf": [list(p) for p in coords],
            "endpoints_plan_m": endpoints,
            "drawn_span_m": width,
            "height_m": None,
            "automation": None,
            "clearance_verified": False,
        })
    return {
        "schema": 1,
        "kind": "selected_dxf_door_geometry",
        "units": {"insunits_code": unit_code, "unit": unit,
                  "source": "$INSUNITS" if header_unit else "explicit_override", "metres_per_unit": factor},
        "transform": {"rotation_degrees": angle, "translation_m": list(offset), "axes": "DXF WCS XY -> plan XZ"},
        "doors": reports,
        "warning": "Selected drawn spans only. Verify drawing revision, opening width, actual height, obstructions, and automation independently. Not a clearance or safety acceptance.",
    }
