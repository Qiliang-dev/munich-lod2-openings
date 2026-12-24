"""Builds the release of a block from the survey's files and checks it.

    build    --lod2 690_5334.gml --dgm1 69*.tif --land-use tn_09162.zip [--osm extract.geojson] [--photo readings.json passages.json] --bbox 690000 5334000 692000 5336000 --out data
    check    data/base/*.city.json [--val3dity path/to/val3dity] [--report validation.json]
    evaluate --lod2 ... --dgm1 ... --land-use ... --bbox ... --truth folder/with/TUM2TWIN/LoD3 [--report accuracy.json]
    overlay  data/base/690_5334.city.json data/osm/690_5334.city.json --out both.city.json
"""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .common import load_config
from .facades import load_rules
from . import check, cityjson, layout, survey

BVV = "Datenquelle: Bayerische Vermessungsverwaltung – www.geodaten.bayern.de; edited: windows, doors and wall colours added"
OSM = "© OpenStreetMap contributors, www.openstreetmap.org/copyright"
CC_BY, ODBL = "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/", "ODbL 1.0, https://opendatacommons.org/licenses/odbl/1-0/"
LICENCES = {"base": (CC_BY, BVV), "osm": (ODBL, f"{OSM}; {BVV} ({CC_BY})")}
LINEAGE = {"base": "Bodies: LoD2 of the Bavarian survey, unchanged. Windows and doors: placed by rule, not observed, unless their source says photo. Wall colours, where given: read from photos. LoD2 with inferred openings, not LoD3.",
           "osm": "The buildings whose openings need OpenStreetMap (shop fronts, passages), whole, to be used in the place of those of the same id in the base layer."}


def town_of(args) -> survey.Town:
    return survey.read(args.lod2, args.dgm1, args.land_use, tuple(args.bbox), load_config("houses"), load_rules())


def build(args) -> dict:
    cfg, rules, town = load_config("houses"), load_rules(), town_of(args)
    zero, layers = (args.bbox[0], args.bbox[1], 0.0), {}
    seen = layout.read_readings(args.photo or [])
    layers["base"] = layout.lay(town, cfg, layout.shop_walls(town, rules, []), seen=seen)
    if args.osm:
        of_map = layout.read_map(args.osm)
        shops, led = layout.shop_walls(town, rules, of_map.shops), layout.passages(town, of_map.lines, seen.passages)
        layers["osm"] = layout.lay(town, cfg, shops, led, {w.split("/")[0] for w, names in shops.items() if names} | set(led), seen)
    tiles = defaultdict(set)
    for h in town.houses:
        c = town.plot(h.gid).centroid
        tiles[f"{int(c.x // 1000)}_{int(c.y // 1000)}"].add(h.gid)
    record = {"bbox": args.bbox, "inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [*args.lod2, *args.dgm1, *args.land_use, *([args.osm] if args.osm else []), *(args.photo or [])]},
              "read_from_photos": {"colours": len(seen.colours.keys() & layers["base"][0].keys()), "walls_with_openings": sum(w.split("/")[0] in layers["base"][0] for w in seen.openings),
                                   "passages": len(seen.passages.get("high_m", {}))}, "layers": {}}
    for layer, (openings, count) in layers.items():
        licence, credit = LICENCES[layer]
        sizes = {}
        for tile, own in sorted(tiles.items()):
            if not own & set(openings):
                continue
            name = f"Munich {tile}: LoD2 buildings with inferred openings" + (", OpenStreetMap layer" if layer == "osm" else "")
            doc = cityjson.model(town, openings, zero, f"{name}. {LINEAGE[layer]} Heights: DHHN2016 (EPSG:7837). Licence: {licence}. {credit}", own, seen.colours)
            sizes[tile] = {"buildings": len(doc["CityObjects"]), "bytes": cityjson.write(args.out / layer / f"{tile}.city.json", doc)}
        record["layers"][layer] = {"licence": licence, "buildings": len(openings), "openings": dict(sorted(count.items())), "tiles": sizes}
    (args.out / "build.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    todo = parser.add_subparsers(dest="todo", required=True)
    for name in ("build", "evaluate"):
        p = todo.add_parser(name)
        for flag in ("--lod2", "--dgm1", "--land-use"):
            p.add_argument(flag, type=Path, nargs="+", required=True)
        p.add_argument("--bbox", type=float, nargs=4, required=True, metavar=("WEST", "SOUTH", "EAST", "NORTH"), help="EPSG:25832")
        if name == "build":
            p.add_argument("--osm", type=Path)
            p.add_argument("--photo", type=Path, nargs="+")
            p.add_argument("--out", type=Path, required=True)
        else:
            p.add_argument("--truth", type=Path, required=True)
            p.add_argument("--report", type=Path)
    p = todo.add_parser("check")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--val3dity", default="val3dity")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--report", type=Path)
    p = todo.add_parser("overlay")
    p.add_argument("base", type=Path)
    p.add_argument("layer", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.todo == "build":
        said = build(args)
    elif args.todo == "check":
        with ProcessPoolExecutor(min(args.workers, len(args.files))) as pool:
            said = list(pool.map(check.check, args.files, [args.val3dity] * len(args.files)))
    elif args.todo == "evaluate":
        from . import evaluate
        said = evaluate.against(town_of(args), args.truth, load_config("houses"), load_rules())
    else:
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in (args.base, args.layer)]
        said = {"bytes": cityjson.write(args.out, cityjson.overlaid(*docs))}
    if getattr(args, "report", None):
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(said, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(said, indent=1, ensure_ascii=False)[:6000])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
