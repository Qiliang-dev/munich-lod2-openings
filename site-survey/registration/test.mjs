import assert from "node:assert/strict";
import {fitRegistration,applyTransform,parseDxf,unitFactor,validateCad} from "./core.mjs";
const near=(x,y,t=1e-8)=>assert.ok(Math.abs(x-y)<t, x+" vs "+y);
const p=[[0,0,0],[4,0,0],[0,3,0],[9,7,0],[1,2,0],[3,2,0],[1,1,2],[9,8,2]];
const fit=(ox)=>p.slice(0,4).map((v,i)=>({id:"R"+i,role:i===3?"holdout":"fit",index:i,target:[v[0]+(i===3?0:ox),v[1]],evidence:"distinct landmark "+i}));
const width={indices:[4,5],distance:2,evidence:"independent ruler"};
const a=fitRegistration(p,fit(0),"plan",.01,width), b=fitRegistration(p,fit(6),"plan",.01,width);
near(a.scaleCheck.error,0);near(b.scaleCheck.error,0);near(a.planMetrics.max,0);near(b.planMetrics.max,6);
assert.equal(b.assessment.plan,"outside_entered_tolerance");assert.equal(a.assessment.height,"not_assessable_from_2d_cad");
const f=(v)=>[10+2*(-v[1]),20+2*v[2],30-2*v[0]];
// Rotation determinant +1: X->-Z Y->-X Z->Y.
const r=[0,1,2,6,7].map((i,j)=>({id:"A"+i,role:j===4?"holdout":"fit",index:i,target:f(p[i]),evidence:"measured 3D distinct "+i}));
const three=fitRegistration(p,r,"3d",.005);
near(three.transform.scale,2);near(three.fitMetrics.max,0);near(three.planMetrics.max,0);near(three.heightMetrics.max,0);applyTransform(three.transform,[2,4,5]).forEach((v,i)=>near(v,f([2,4,5])[i]));
assert.throws(()=>fitRegistration(p,r.map(x=>({...x,target:[p[x.index][0]+p[x.index][2]*.8,p[x.index][1]+p[x.index][2]*.2,0]})),"3d",.01),/span volume/);
assert.throws(()=>fitRegistration(p,[...fit(0),{...fit(0)[0],id:"duplicate"}],"plan",.01),/unique/);
assert.throws(()=>fitRegistration(p,fit(0),"plan",.01,{...width,indices:[0,5]}),/separate/);
assert.equal(fitRegistration(p,fit(0).slice(0,3),"plan",null).assessment.plan,"unknown");
assert.equal(fitRegistration(p,fit(0),"plan",null).assessment.plan,"measured_no_tolerance");
const tilted=p.map(([x,y,z])=>[x,Math.cos(.7)*y-Math.sin(.7)*z,Math.sin(.7)*y+Math.cos(.7)*z]);
const flat=fitRegistration(tilted,fit(0),"plan",.01,width);near(flat.planMetrics.max,0);near(flat.planeMetrics.max,0);
const missingHeight=r.map((x,i)=>i===4?{...x,target:[...x.target.slice(0,2),x.target[2]+.3]}:x);
near(fitRegistration(p,missingHeight,"3d",.01).heightMetrics.max,.3);
assert.equal(unitFactor(0),null);assert.equal(unitFactor(4),.001);
const dxf="0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nLINE\n8\n0\n10\n0\n20\n0\n30\n0\n11\n1000\n21\n2000\n31\n0\n0\nENDSEC\n0\nEOF\n";
const d=validateCad(parseDxf(dxf,"fictional.dxf"));assert.equal(d.unitCode,4);assert.deepEqual(d.segments[0].slice(0,4),[0,0,1000,2000]);
console.log("PASS: planar arbitrary orientation, 3D similarity, repeated bay, independent scale, missing checks, height residual, rank/duplicate rejection, DXF units & line");


const blockDxf="0\nSECTION\n2\nBLOCKS\n0\nBLOCK\n2\nB\n70\n0\n10\n1\n20\n1\n30\n0\n0\nLINE\n8\n0\n10\n1\n20\n1\n30\n0\n11\n3\n21\n1\n31\n0\n0\nENDBLK\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nINSERT\n8\n0\n2\nB\n10\n10\n20\n20\n30\n0\n41\n2\n42\n1\n50\n90\n0\nENDSEC\n0\nEOF\n";
const blk=parseDxf(blockDxf,"fictional-block.dxf").segments[0];[10,20,10,24].forEach((v,i)=>near(blk[i],v));console.log("PASS: nonzero block origin, scaling, rotation and insertion");
