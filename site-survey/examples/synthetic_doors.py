"""Generate fictional, reproducible DXF span geometry and its explicit selection.

No actual site files or dimensions are used. The selected span is exactly 3.2m.
"""
import argparse
import json
from pathlib import Path


def generate(folder, *, unitless=False):
    import ezdxf
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2010")
    doc.units = 0 if unitless else 4  # fictional millimetre drawing
    doc.layers.new("EXAMPLE_OPENING_SPAN")
    block = doc.blocks.new("EXAMPLE_OPENING")
    line = block.add_line((0, 0), (3200, 0), dxfattribs={"layer": "EXAMPLE_OPENING_SPAN"})
    block.add_text("Example span (verify separately)")
    insert = doc.modelspace().add_blockref("EXAMPLE_OPENING", (1000, 2000), dxfattribs={"rotation": 90})
    # Drawing WCS span: (1000, 2000) -> (1000, 5200) mm.
    # Rotate plan another 90 degrees then translate [10, 20] metres:
    # (8,21) -> (4.8,21); span remains exactly 3.2 metres.
    selection = {
        "doors": [{"id": "fictional-opening", "insert_handle": insert.dxf.handle, "line_handle": line.dxf.handle}],
        "transform": {"rotation_degrees": 90, "translation_m": [10, 20]},
    }
    if unitless:
        selection["unit_override"] = "mm"
    path = folder / "fictional-opening.dxf"
    spec = folder / "fictional-opening-selection.json"
    if path.exists() or spec.exists():
        raise FileExistsError("Use a fresh destination folder for the synthetic fixture")
    doc.saveas(path)
    spec.write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
    return path, spec


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    parser.add_argument("--unitless", action="store_true")
    args = parser.parse_args()
    for path in generate(args.outdir, unitless=args.unitless):
        print(path)
