/* RobotTwin Lab: fictional, deterministic resource-time scheduling. No real control. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.RobotTwin=api;})(typeof globalThis==='object'?globalThis:this,()=>{
'use strict';
const colors=['#48d5ed','#a9e677','#dd9df8','#ffad61'];
const resources={corridor:{label:'Shared transfer aisle',color:'#f5ba66'},handover:{label:'Handover cell',color:'#a9e677'}};
const limit=(v,min,max,name,integer=false)=>{v=Number(v); if(!Number.isFinite(v)||v<min||v>max||(integer&&!Number.isInteger(v)))throw new RangeError(name+' must be '+(integer?'an integer ':'')+'between '+min+' and '+max);return v;};
function config(input={}){return {robots:limit(input.robots??3,1,4,'Robots',true),jobsPerRobot:limit(input.jobsPerRobot??2,1,10,'Jobs per robot',true),speed:limit(input.speed??1.5,.5,3,'Speed'),dwell:limit(input.dwell??12,2,60,'Handover dwell'),pick:limit(input.pick??4,1,30,'Pickup dwell'),stagger:limit(input.stagger??0,0,40,'Release interval')};}
const distance=path=>path.slice(1).reduce((sum,p,i)=>sum+Math.hypot(p[0]-path[i][0],p[1]-path[i][1]),0);
function route(robot,cfg){
 const z=4+3.1*robot,home=[3,z],bay=[17,z],aisle=[[3,z],[8,9],[15,9],[17,z]],cell=[bay,[19.3,9],[21.5,9]];
 return [
 {kind:'pick',label:'Pickup pallet',path:[home],duration:cfg.pick,startLoaded:false,endLoaded:true},
 {kind:'outbound',label:'Loaded transfer',resource:'corridor',path:aisle,duration:distance(aisle)/cfg.speed,startLoaded:true,endLoaded:true},
 {kind:'handover',label:'Deliver pallet and disengage',resource:'handover',path:cell,duration:2*distance(cell)/cfg.speed+cfg.dwell,travel:distance(cell)/cfg.speed,dwell:cfg.dwell,startLoaded:true,endLoaded:false},
 {kind:'return',label:'Empty return',resource:'corridor',path:aisle.slice().reverse(),duration:distance(aisle)/cfg.speed,startLoaded:false,endLoaded:false}
 ];
}
function checkIntervals(events){
 const pairs=[];for(let i=0;i<events.length;i++){const a=events[i];if(!a.resource)continue;
 for(let j=i+1;j<events.length;j++){const b=events[j];if(a.robot===b.robot||a.resource!==b.resource)continue;
 const start=Math.max(a.start,b.start),end=Math.min(a.end,b.end);
 if(end-start>1e-8)pairs.push({resource:a.resource,robots:[a.robot,b.robot],start,end,seconds:end-start});
 }}return pairs.sort((a,b)=>a.start-b.start||a.resource.localeCompare(b.resource));
}
function solve(input,policy='reserved'){
 const cfg=config(input);if(!['reserved','uncoordinated'].includes(policy))throw new Error('Unknown policy');
 const free={corridor:0,handover:0},fleet=Array.from({length:cfg.robots},(_,robot)=>({robot,ready:robot*cfg.stagger,job:0,phase:0,route:route(robot,cfg)})),events=[];
 while(fleet.some(r=>r.job<cfg.jobsPerRobot)){
 const r=fleet.filter(r=>r.job<cfg.jobsPerRobot).sort((a,b)=>a.ready-b.ready||a.robot-b.robot)[0];
 const phase=r.route[r.phase],ready=r.ready,wait=policy==='reserved'&&phase.resource?Math.max(0,free[phase.resource]-ready):0,start=ready+wait,end=start+phase.duration;
 if(phase.resource&&policy==='reserved')free[phase.resource]=end;
 events.push({...phase,robot:r.robot,job:r.job+1,ready,start,end,wait});
 r.ready=end;r.phase++;if(r.phase===r.route.length){r.phase=0;r.job++;}
 }
 const overlaps=checkIntervals(events),makespan=Math.max(...events.map(e=>e.end)),totalJobs=cfg.robots*cfg.jobsPerRobot,totalWait=events.reduce((a,e)=>a+e.wait,0);
 const perResource=Object.keys(resources).map(resource=>{
 const intervals=events.filter(e=>e.resource===resource).sort((a,b)=>a.start-b.start),demand=intervals.reduce((sum,e)=>sum+e.duration,0);
 let union=0,lastEnd=0;for(const e of intervals){union+=Math.max(0,e.end-Math.max(lastEnd,e.start));lastEnd=Math.max(lastEnd,e.end);}
 return {resource,label:resources[resource].label,demandSeconds:demand,occupiedSeconds:union,occupancy:union/makespan,pairOverlapSeconds:overlaps.filter(o=>o.resource===resource).reduce((a,o)=>a+o.seconds,0)};
 });
 return {schema:1,synthetic:true,policy,config:cfg,events,overlaps,metrics:{jobs:totalJobs,makespan,totalWait,nominalJobsPerHour:totalJobs*3600/makespan,conflictPairs:overlaps.length,pairOverlapSeconds:overlaps.reduce((sum,o)=>sum+o.seconds,0),resources:perResource},limitations:'Exclusive abstract resource reservations only. Not a real trajectory or collision/safety guarantee. Uncoordinated baseline is simultaneous demand, not achievable throughput. Waiting bays and all geometry are fictional.'};
}
function along(path,p){if(path.length===1)return {x:path[0][0],z:path[0][1],heading:0};let remaining=Math.max(0,Math.min(1,p))*distance(path);for(let i=1;i<path.length;i++){const a=path[i-1],b=path[i],d=Math.hypot(b[0]-a[0],b[1]-a[1]);if(remaining<=d||i===path.length-1){const f=d?Math.min(1,remaining/d):1;return {x:a[0]+(b[0]-a[0])*f,z:a[1]+(b[1]-a[1])*f,heading:Math.atan2(b[1]-a[1],b[0]-a[0])};}remaining-=d;} }
function stateAt(s,time){
 const bounded=Math.max(0,Math.min(s.metrics.makespan,time)),t=s.metrics.makespan-bounded<1e-7?s.metrics.makespan:bounded;
 const robots=Array.from({length:s.config.robots},(_,robot)=>{
 const events=s.events.filter(e=>e.robot===robot),next=events.find(e=>t<e.end), color=colors[robot],home=events[0].path[0];
 if(!next)return {robot,job:s.config.jobsPerRobot,phase:'Complete',status:'complete',loaded:false,color,...along([home],0)};
 if(t<next.ready)return {robot,job:next.job,phase:'Not released',status:'idle',loaded:next.startLoaded,color,...along([next.path[0]],0)};
 if(t<next.start)return {robot,job:next.job,phase:'Waiting for '+resources[next.resource].label,status:'waiting',loaded:next.startLoaded,color,...along(next.path,0)};
 let elapsed=t-next.start,loc,loaded=next.startLoaded;
 if(next.kind==='handover'){
 if(elapsed<next.travel)loc=along(next.path,elapsed/next.travel);
 else if(elapsed<next.travel+next.dwell)loc=along(next.path,1);
 else {loc=along(next.path.slice().reverse(),(elapsed-next.travel-next.dwell)/next.travel);loaded=false;}
 }else loc=along(next.path,elapsed/next.duration);
 if(next.kind==='pick')loaded=elapsed>=next.duration-1e-8;
 return {robot,job:next.job,phase:next.label,status:'active',resource:next.resource??null,loaded,color,...loc};
 });
 return {time:t,robots,conflicts:s.overlaps.filter(o=>o.start<=t&&t<o.end),completedJobs:s.events.filter(e=>e.kind==='return'&&e.end<=t).length};
}
return {colors,resources,config,route,solve,stateAt,checkIntervals,distance};
});
