"""Fit a planar similarity from paired, independently matched landmarks.
This is a 2D alignment aid, not a 3D registration or clearance proof.
"""
from __future__ import annotations
import math
from typing import Any

def finite_xy(value, where):
    if not isinstance(value, (tuple, list)) or len(value) != 2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in value):
        raise ValueError(f"{where}: expected two finite coordinates")
    return tuple(map(float,value))

def fit(data: dict[str, Any]) -> dict[str, Any]:
    """Unweighted least squares: target = scale * R * source + translation."""
    anchors=data.get("anchors")
    if not isinstance(anchors,list) or len(anchors)<3:
        raise ValueError("Use at least three independently matched landmarks")
    names=[a.get("id") for a in anchors]
    if any(not isinstance(n,str) or not n.strip() for n in names) or len(set(names))!=len(names):
        raise ValueError("Unique nonempty landmark IDs required")
    src=[finite_xy(a.get("source"),a["id"]+" source") for a in anchors]
    dst=[finite_xy(a.get("target_m"),a["id"]+" target_m") for a in anchors]
    def centroid(points):
        return tuple(sum(v[i] for v in points)/len(points) for i in range(2))
    def centered(points):
        mx,my=centroid(points)
        return [(x-mx,y-my) for x,y in points]
    s,t=centered(src),centered(dst)
    def spread(points):
        xx=sum(x*x for x,y in points); yy=sum(y*y for x,y in points)
        xy=sum(x*y for x,y in points); total=xx+yy
        if total<=0 or (xx*yy-xy*xy)/(total*total)<1e-8:
            raise ValueError("Anchors are coincident or almost collinear; spread them across the site")
        return total
    denom=spread(s); spread(t)
    a=sum(x*u+y*v for (x,y),(u,v) in zip(s,t))/denom
    b=sum(x*v-y*u for (x,y),(u,v) in zip(s,t))/denom
    scale=math.hypot(a,b)
    if not math.isfinite(scale) or scale<=0: raise ValueError("Degenerate similarity fit")
    sx,sy=centroid(src); tx,ty=centroid(dst)
    ox,oy=tx-a*sx+b*sy,ty-b*sx-a*sy
    def transform(point):
        x,y=point
        return [a*x-b*y+ox,b*x+a*y+oy]
    residuals=[]
    for name,p,q in zip(names,src,dst):
        pred=transform(p); err=math.dist(pred,q)
        residuals.append({"id":name,"predicted_m":pred,"target_m":list(q),"residual_m":err})
    checks=[]
    for check in data.get("holdout",[]):
        name=check.get("id")
        if not isinstance(name,str) or not name.strip() or name in names or any(c["id"]==name for c in checks):
            raise ValueError("Holdout IDs must be unique and separate from fit anchors")
        q=finite_xy(check.get("target_m"),name)
        pred=transform(finite_xy(check.get("source"),name))
        checks.append({"id":name,"predicted_m":pred,"target_m":list(q),"residual_m":math.dist(pred,q)})
    def metrics(values):
        return {"rmse_m":math.sqrt(sum(v["residual_m"]**2 for v in values)/len(values)),"max_m":max(v["residual_m"] for v in values)} if values else None
    return {"schema":1,"kind":"planar_similarity","scale_m_per_source_unit":scale,"rotation_degrees":math.degrees(math.atan2(b,a)),"translation_m":[ox,oy],"matrix_2x2":[[a,-b],[b,a]],"fit_anchors":residuals,"fit_metrics":metrics(residuals),"holdout":checks,"holdout_metrics":metrics(checks),"warning":"2D fit only; independently verify units, landmarks and held-out measurements. Not a safety or clearance acceptance."}
