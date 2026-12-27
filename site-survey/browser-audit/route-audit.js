/* Generic, offline route review. SAT.js 0.9.0 + RBush 3.0.1. No operational control. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./SAT.js'),require('./rbush.min.js'));else root.SurveyAudit=factory(root.SAT,root.RBush)})(typeof globalThis!=='undefined'?globalThis:this,function(SAT,RBush){'use strict';
 const norm=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1]);
 const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
 function boxPoly(o){return new SAT.Box(new SAT.Vector(o.x1,o.z1),o.x2-o.x1,o.z2-o.z1).toPolygon()}
 function rect(a,b,halfL,halfW){let d=norm(a,b),ux=(b[0]-a[0])/d,uz=(b[1]-a[1])/d,vx=-uz,vz=ux;return [[a[0]-ux*halfL+vx*halfW,a[1]-uz*halfL+vz*halfW],[a[0]-ux*halfL-vx*halfW,a[1]-uz*halfL-vz*halfW],[b[0]+ux*halfL-vx*halfW,b[1]+uz*halfL-vz*halfW],[b[0]+ux*halfL+vx*halfW,b[1]+uz*halfL+vz*halfW]]}
 function poly(p){return new SAT.Polygon(new SAT.Vector(0,0),p.map(v=>new SAT.Vector(...v)))}
 function bounds(p){return {minX:Math.min(...p.map(v=>v[0])),maxX:Math.max(...p.map(v=>v[0])),minY:Math.min(...p.map(v=>v[1])),maxY:Math.max(...p.map(v=>v[1]))}}
 function tag(o){return ['wall','partition','column','fixed'].includes(o.kind)?'fixed':o.kind==='mobile'?'mobile':'occupancy'}
 function evaluate(layout,points,cfg){
  if(!Array.isArray(points)||points.length<2||points.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)))throw Error('Invalid points');
  const {width,length,margin=0,extra=0,speed=1,turnRate=90,pick=0,drop=0,wait=0}=cfg;
  if(![width,length,margin,extra,speed,turnRate,pick,drop,wait].every(Number.isFinite)||width<=0||length<=0||speed<=0||turnRate<=0||[margin,extra,pick,drop,wait].some(x=>x<0))throw Error('Invalid dimensions/times');
  const halfL=length/2+margin+extra,halfW=width/2+margin,r=Math.hypot(halfL,halfW);
  let obstacles=[...(layout.racks||[]),...(layout.columns||[]),...(layout.pallets||[]),...(layout.walls||[])].filter(o=>[o.x1,o.x2,o.z1,o.z2].every(Number.isFinite)&&o.x2>o.x1&&o.z2>o.z1).map((o,i)=>({...o,id:i,minX:o.x1,maxX:o.x2,minY:o.z1,maxY:o.z2,poly:boxPoly(o)}));
  const tree=new RBush();tree.load(obstacles); const classify=(c)=>({fixed:c.filter(o=>tag(o)==='fixed').map(o=>o.name),mobile:c.filter(o=>tag(o)==='mobile').map(o=>o.name),occupancy:c.filter(o=>tag(o)==='occupancy').map(o=>o.name)});
  let segments=[],turns=[],doors=[],total=0,angleTotal=0;
  for(let i=1;i<points.length;i++){let a=points[i-1],b=points[i],d=norm(a,b);if(d<1e-8)continue;let dx=(b[0]-a[0])/d,dz=(b[1]-a[1])/d,p=rect(a,b,halfL,halfW),q=poly(p),c=tree.search(bounds(p)).filter(o=>SAT.testPolygonPolygon(q,o.poly));let outside=p.some(v=>v[0]<0||v[0]>layout.width||v[1]<0||v[1]>layout.depth);let seg={i:i-1,start:total,end:total+d,length:d,polygon:p,outside,...classify(c)};segments.push(seg);
   for(let g of layout.doors||[]){if(g.axis!=='z'||!Number.isFinite(g.width)||!Number.isFinite(g.x)||!Number.isFinite(g.z1)||!Number.isFinite(g.z2)||Math.abs(b[0]-a[0])<1e-8)continue;let t=(g.x-a[0])/(b[0]-a[0]);if(t<0||t>1||(i>1&&t<1e-9))continue;let z=a[1]+(b[1]-a[1])*t;if(z<g.z1||z>g.z2)continue;let projected=2*(Math.abs(dx)*halfW+Math.abs(dz)*halfL),left=z-g.z1-projected/2,right=g.z2-z-projected/2;doors.push({id:g.id,i:i-1,at:total+d*t,width:g.width,projected,sideMargin:Math.min(left,right),source:g.source,unconfirmed:true});}
   total+=d;
   if(i<points.length-1){let e=points[i+1],dn=norm(b,e);if(dn<1e-8)continue;let angle=Math.acos(clamp(dx*(e[0]-b[0])/dn+dz*(e[1]-b[1])/dn,-1,1))*180/Math.PI;if(angle>.1){angleTotal+=angle;let circle=new SAT.Circle(new SAT.Vector(...b),r);let c=tree.search({minX:b[0]-r,maxX:b[0]+r,minY:b[1]-r,maxY:b[1]+r}).filter(o=>SAT.testPolygonCircle(o.poly,circle));turns.push({i,at:total,angle,radius:r,center:b,outside:b[0]-r<0||b[0]+r>layout.width||b[1]-r<0||b[1]+r>layout.depth,...classify(c)});}}
  }
  return {segments,turns,doors,total,angleTotal,seconds:{drive:total/speed,turn:angleTotal/turnRate,pick,drop,wait,total:total/speed+angleTotal/turnRate+pick+drop+wait},assumptions:{...cfg,halfL,halfW},limitations:'Centered rectangular body swept along candidate line; full conservative circle around turns. Not vehicle kinematics, real obstacle occupancy, official RCS path, stopping distance, safety or acceptance.'};
 }
 return {evaluate,rect};
});
