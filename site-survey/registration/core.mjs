import {Matrix,SVD,determinant} from "ml-matrix";
import DxfParser from "dxf-parser";
const finite=v=>typeof v==="number"&&Number.isFinite(v);
const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const center=ps=>ps[0].map((_,j)=>ps.reduce((s,p)=>s+p[j],0)/ps.length);
const rank=(ps,r)=>{const s=new SVD(new Matrix(ps),{autoTranspose:true}).diagonal;return s.length>=r&&s[0]>0&&s[r-1]/s[0]>1e-5;};
export function applyTransform(t,p){if(!vec(p,3))throw Error("Invalid source XYZ");return t.rotation.map((r,i)=>t.scale*dot(r,p)+t.translation[i]);}
export function fitRegistration(points, rows, mode, tolerance, width){
  if(!Array.isArray(points)||!Array.isArray(rows)||rows.length>150||!["plan","3d"].includes(mode))throw Error("Invalid input");
  if(tolerance!==null&&(!finite(tolerance)||tolerance<=0))throw Error("Tolerance must be positive metres");
  const plan=mode==="plan", min=plan?3:4, used=new Set(), ids=new Set();
  const valid=rows.map(r=>{
    if(!r||typeof r.id!=="string"||!r.id.trim()||ids.has(r.id.trim())||!["fit","holdout"].includes(r.role)||!Number.isInteger(r.index)||r.index<0||r.index>=points.length||used.has(r.index)||!vec(r.target,plan?2:3)||typeof r.evidence!=="string"||!r.evidence.trim())throw Error("Every landmark needs a unique name/point index, role, numeric target and evidence");
    const source=points[r.index].slice(0,3);
    if(!vec(source,3)||!source.every(x=>Math.abs(x)<1e8)||!r.target.every(x=>Math.abs(x)<1e8))throw Error("Invalid or excessive coordinates");
    ids.add(r.id.trim());used.add(r.index);
    return {...r,id:r.id.trim(),source,target:plan?[...r.target,0]:[...r.target]};
  });
  const a=valid.filter(r=>r.role==="fit"),h=valid.filter(r=>r.role==="holdout");
  if(a.length<min)throw Error("Need "+min+" independently matched fit landmarks");
  if(valid.some((r,i)=>valid.slice(0,i).some(q=>dist(r.source,q.source)<1e-8||dist(r.target,q.target)<1e-8)))throw Error("Duplicate physical coordinates cannot count as independent landmarks");
  const s=a.map(x=>x.source),t=a.map(x=>x.target),cs=center(s),ct=center(t),sc=s.map(p=>p.map((x,i)=>x-cs[i])),tc=t.map(p=>p.map((x,i)=>x-ct[i]));
  if(!rank(sc,plan?2:3)||!rank(tc,plan?2:3))throw Error(plan?"Landmarks must span a plane, not a line":"3D landmarks must span volume, not one plane; use measured elevations");
  const X=new Matrix(sc),Y=new Matrix(tc),cov=X.transpose().mmul(Y),svd=new SVD(cov);
  const U=svd.leftSingularVectors,V=svd.rightSingularVectors;
  const D=Matrix.eye(3);if(determinant(V.mmul(U.transpose()))<0)D.set(2,2,-1);
  const R=V.mmul(D).mmul(U.transpose()).to2DArray();
  const den=sc.reduce((sum,p)=>sum+dot(p,p),0),scale=svd.diagonal.reduce((sum,x,i)=>sum+x*D.get(i,i),0)/den;
  if(!finite(scale)||scale<=0||scale>1e8)throw Error("Degenerate scale");
  const translation=ct.map((x,i)=>x-scale*dot(R[i],cs));
  const transform={scale,rotation:R,translation,matrix:[...R.map((r,i)=>[...r.map(v=>v*scale),translation[i]]),[0,0,0,1]]};
  const residuals=valid.map(r=>{const pred=applyTransform(transform,r.source),delta=pred.map((p,i)=>p-r.target[i]);return {...r,predicted:pred,deltaXY:delta.slice(0,2),planError:Math.hypot(...delta.slice(0,2)),zError:plan?null:Math.abs(delta[2]),planeDeviation:plan?Math.abs(delta[2]):null,error:Math.hypot(...delta)}});
  function stats(list,key){return list.length?{rmse:Math.sqrt(list.reduce((s,r)=>s+r[key]**2,0)/list.length),max:Math.max(...list.map(r=>r[key]))}:null;}
  const af=residuals.filter(r=>r.role==="fit"),hf=residuals.filter(r=>r.role==="holdout");
  const assess=(m)=>!m?"unknown":tolerance===null?"measured_no_tolerance":m.max<=tolerance?"within_entered_tolerance":"outside_entered_tolerance";
  let scaleCheck=null;
  if(width){
    if(!Array.isArray(width.indices)||width.indices.length!==2||width.indices[0]===width.indices[1]||width.indices.some(i=>!Number.isInteger(i)||i<0||i>=points.length||used.has(i))||!finite(width.distance)||width.distance<=0||typeof width.evidence!=="string"||!width.evidence.trim())throw Error("Scale check needs two separate point indices, independent measured distance and evidence");
    const native=dist(points[width.indices[0]].slice(0,3),points[width.indices[1]].slice(0,3));
    if(!finite(native)||native<=1e-8)throw Error("Invalid independent scale pair");
    scaleCheck={...width,native,estimated:scale*native,error:Math.abs(scale*native-width.distance)};
  }
  const planMetrics=stats(hf,"planError"), heightMetrics=plan?null:stats(hf,"zError"), planeMetrics=plan?stats(residuals,"planeDeviation"):null,fitMetrics=stats(af,"error");
  return {schema:"survey-registration/v1",mode,transform,fitMetrics,planMetrics,heightMetrics,planeMetrics,scaleCheck,tolerance,residuals,
    assessment:{fit:assess(fitMetrics),scale:scaleCheck?assess({max:scaleCheck.error}):"unknown",plan:assess(planMetrics),height:plan?"not_assessable_from_2d_cad":assess(heightMetrics),samePlane:plan?assess(planeMetrics):"not_applicable"},
    warning:"Candidate similarity fit, not a safety/clearance certificate. Independent field evidence must identify the same physical landmarks; no transfer across components. 2D plan does not establish absolute elevation."};
}
const factorByCode={1:.0254,2:.3048,4:.001,5:.01,6:1,7:1000,10:.9144,14:.1};
export const unitFactor=c=>factorByCode[c]??null;
export function parseDxf(text,name){
  if(typeof text!=="string"||text.length>12000000)throw Error("DXF too large or invalid");
  const doc=new DxfParser().parseSync(text);
  if(!doc||!Array.isArray(doc.entities))throw Error("Invalid ASCII DXF");
  const segments=[],skipped={};
  const skip=k=>skipped[k]=(skipped[k]||0)+1;
  const xy=p=>p&&finite(p.x)&&finite(p.y)?[p.x,p.y]:null;
  const ident=p=>p;
  const standard=e=>{const v=e.extrusionDirection;return (!v||((v.x||0)===0&&(v.y||0)===0&&(v.z??1)===1))&&(!e.extrusionDirectionX&&!e.extrusionDirectionY&&(e.extrusionDirectionZ??1)===1);};
  function add(a,b,e,fn,type=e.type){
    if(!a||!b)return;const x=fn(a),y=fn(b);if([...x,...y].every(finite)&&dist(x,y)>1e-10){if(segments.length>=100000)throw Error("DXF exceeds 100,000 preview segments");segments.push([...x,...y,String(e.layer||"0"),type,String(e.handle||"block-derived")]);}
  }
  function visit(e,fn,chain){
    if(e.inPaperSpace||e.paperSpace)return;
    if(!standard(e)){skip(e.type+" non-planar extrusion");return;}
    if(e.type==="INSERT"){
      const b=doc.blocks?.[e.name],p=xy(e.position),base=xy(b?.position)||[0,0],sx=e.xScale??1,sy=e.yScale??1,angle=(e.rotation??0)*Math.PI/180;
      if(!b||!p||!finite(sx)||!finite(sy)||!finite(angle)||chain.includes(e.name)||chain.length>=12||(e.columnCount??1)>1||(e.rowCount??1)>1){skip("INSERT unsupported/array");return;}
      if(b.xrefPath){skip("External reference");return;}
      const c=Math.cos(angle),s=Math.sin(angle),f=q=>{const x=(q[0]-base[0])*sx,y=(q[1]-base[1])*sy;return fn([p[0]+c*x-s*y,p[1]+s*x+c*y]);};
      for(const child of b.entities||[])visit(child,f,[...chain,e.name]);return;
    }
    if(e.type==="LINE"){add(xy(e.vertices?.[0]),xy(e.vertices?.[1]),e,fn);return;}
    if(e.type==="LWPOLYLINE"||e.type==="POLYLINE"){
      const v=e.vertices||[];if(e.is3dPolyline||e.is3dPolygonMesh||e.isPolyfaceMesh||v.some(x=>x.bulge)){skip(e.type+" curved/mesh");return;}
      for(let i=1;i<v.length;i++)add(xy(v[i-1]),xy(v[i]),e,fn);
      if(e.shape&&v.length>2)add(xy(v.at(-1)),xy(v[0]),e,fn);return;
    }
    skip(e.type);
  }
  for(const e of doc.entities)visit(e,ident,[]);
  if(!segments.length)throw Error("No supported plan line geometry: use CAD coordinates or ezdxf export");
  return {schema:"survey-cad-plan/v1",name,unitCode:doc.header?.["$INSUNITS"]??0,segments,skipped,note:"Preview: supported straight lines and blocks only; unsupported geometry is counted, not guessed."};
}
export function validateCad(d){
  if(!d||d.schema!=="survey-cad-plan/v1"||typeof d.name!=="string"||!Array.isArray(d.segments)||d.segments.length<1||d.segments.length>100000||d.segments.some(s=>!Array.isArray(s)||!vec(s.slice(0,4),4)||s.slice(0,4).some(v=>Math.abs(v)>1e12)))throw Error("Invalid plan JSON");
  return d;
}
