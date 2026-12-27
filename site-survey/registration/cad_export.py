from pathlib import Path
import json, sys, collections, math
import ezdxf
from ezdxf.disassemble import recursive_decompose
from ezdxf.path import make_path
if len(sys.argv)!=3: raise SystemExit('Usage: python cad_export.py input.dxf /private/output.json')
p=Path(sys.argv[1]); d=ezdxf.readfile(p)
segments=[]; skipped=collections.Counter()
metres_per_unit={1:.0254,2:.3048,4:.001,5:.01,6:1,7:1000,10:.9144,14:.1}.get(d.units)
flattening_distance=0.01/metres_per_unit if metres_per_unit else 10
for e in recursive_decompose(d.modelspace()):
    typ=e.dxftype()
    try:
        if typ=='LINE':
            vs=[e.dxf.start,e.dxf.end]
        elif typ in ('LWPOLYLINE','POLYLINE','ARC','CIRCLE','ELLIPSE','SPLINE'):
            vs=list(make_path(e).flattening(distance=flattening_distance,segments=8))
        else:
            skipped[typ]+=1;continue
        for a,b in zip(vs,vs[1:]):
            vals=[a.x,a.y,b.x,b.y]
            if all(math.isfinite(x) for x in vals) and a!=b:
                segments.append([*vals,e.dxf.layer,typ, str(e.dxf.handle or 'block-derived')])
    except (ValueError,TypeError,AttributeError,NotImplementedError):
        skipped[typ]+=1
data={'schema':'survey-cad-plan/v1','name':p.name,'unitCode':d.units,'segments':segments,'skipped':dict(skipped),'note':f'Modelspace plan preview, flattened blocks; arcs approximated at {flattening_distance:g} native units. Unitless header requires explicit metres-per-unit confirmation. Entity handles may be duplicate or block-derived; verify in CAD. Plan only; no elevation.'}
Path(sys.argv[2]).write_text(json.dumps(data,ensure_ascii=True,separators=(',',':'),allow_nan=False),encoding='utf-8')
print('segments',len(segments),'skipped',skipped,'unitCode',d.units)
