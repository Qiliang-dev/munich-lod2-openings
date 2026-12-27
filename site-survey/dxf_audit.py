"""Read-only DXF layer inventory, with candidate door labels, not geometry inference."""
from __future__ import annotations
from collections import Counter
import re
from pathlib import Path

DOOR = re.compile(r"\b(?:door|gate|portal|shutter|tor|tuer|tür|tore)\b|门|扉|シャッター", re.I)

def audit(path):
    try:
        import ezdxf
    except ImportError as exc:
        raise RuntimeError("Optional DXF reader missing. Install ezdxf in a private virtual environment.") from exc
    doc=ezdxf.readfile(Path(path))
    counts=Counter(); labels=[]
    for e in doc.modelspace():
        kind=e.dxftype()
        layer=str(e.dxf.layer)
        counts[layer,kind]+=1
        if kind in {"TEXT","MTEXT","INSERT"}:
            value=e.dxf.text if kind=="TEXT" else e.plain_text() if kind=="MTEXT" else e.dxf.name
            if DOOR.search(str(value)) or DOOR.search(layer):
                p=e.dxf.insert
                labels.append({"entity_type":kind,"handle":str(e.dxf.handle),"layer":layer,"label":str(value),"insertion_dxf":[float(p[0]),float(p[1]),float(p[2])],"provenance":"candidate","warning":"Insertion point is not a surveyed door opening or motion direction"})
    return {"schema":1,"dxf_version":doc.dxfversion,"insunits_code":int(doc.header.get("$INSUNITS",0)),"layers":[{"layer":layer,"entity_type":kind,"count":count} for (layer,kind),count in sorted(counts.items())],"door_label_candidates":labels,"warning":"Native drawing units; confirm $INSUNITS, blocks, plan axes and actual opening extents. No route or door automation inferred."}
