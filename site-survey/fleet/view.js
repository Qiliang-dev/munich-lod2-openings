/* Local-only canvas rendering and accessible DOM controls. */
(function(){
'use strict';
const F=RobotTwin,by=id=>document.getElementById(id),canvas=by('scene'),ctx=canvas.getContext('2d');
const fmt=n=>n.toFixed(1),percent=n=>(100*n).toFixed(0)+'%',pad=r=>'AGV '+String(r+1).padStart(2,'0');
let simulated,raw,reserved,time=0,playing=false,previous=0,frame=null,lastStatus='',lastTextTime=-Infinity;
function settings(){return {robots:by('robots').value,jobsPerRobot:by('jobs').value,speed:by('speed').value,dwell:by('dwell').value,stagger:by('stagger').value};}
function select(){simulated=by('policy').value==='reserved'?reserved:raw;}
function calculate(){try{const cfg=settings();reserved=F.solve(cfg,'reserved');raw=F.solve(cfg,'uncoordinated');select();stop();time=0;by('seek').max=simulated.metrics.makespan;by('error').textContent='';renderMetrics();renderTimeline();render();}catch(e){by('error').textContent=e.message;}}
function textCell(row,value){const td=document.createElement('td');td.textContent=value;row.append(td);return td;}
function rows(container,values){const body=by(container);body.replaceChildren();for(const list of values){const row=document.createElement('tr');for(const val of list)textCell(row,val);body.append(row);}}
function renderMetrics(){
 const m=simulated.metrics,rm=reserved.metrics,um=raw.metrics;
 by('metrics').innerHTML='';for(const [label,value] of [['Jobs',m.jobs],['Makespan',fmt(m.makespan)+' s'],['Queue',fmt(m.totalWait)+' s'],['Overlaps',m.conflictPairs]]){const el=document.createElement('div');el.className='metric';const n=document.createElement('strong');n.textContent=value;el.append(n);const s=document.createElement('span');s.textContent=label;el.append(s);by('metrics').append(el);}
 rows('comparison',[['Makespan (s)',fmt(rm.makespan),fmt(um.makespan)],['Queue (s)',fmt(rm.totalWait),fmt(um.totalWait)],['Overlap pairs',rm.conflictPairs,um.conflictPairs],['Pair-overlap seconds',fmt(rm.pairOverlapSeconds),fmt(um.pairOverlapSeconds)],['Nominal jobs/hour',fmt(rm.nominalJobsPerHour),fmt(um.nominalJobsPerHour)]]);
 rows('util',m.resources.map(r=>[r.label,percent(r.occupancy),percent(r.demandSeconds/m.makespan)]));
 rows('conflicts',simulated.overlaps.length?simulated.overlaps.map(o=>[F.resources[o.resource].label,o.robots.map(pad).join(' / '),fmt(o.start)+' s',fmt(o.end)+' s']):[['No declared resource overlaps','—','—','—']]);
}
function renderTimeline(){const div=by('timeline');div.replaceChildren();for(let i=0;i<simulated.config.robots;i++){const row=document.createElement('div');row.className='timeline-row';const lab=document.createElement('div');lab.className='timeline-label';lab.textContent=pad(i);lab.style.color=F.colors[i];const track=document.createElement('div');track.className='track';function bar(start,end,color,label){const el=document.createElement('span');el.className='bar';el.style.left=start/simulated.metrics.makespan*100+'%';el.style.width=(end-start)/simulated.metrics.makespan*100+'%';el.style.background=color;el.title=label+' · '+fmt(start)+'–'+fmt(end)+' s';track.append(el);}
for(const e of simulated.events.filter(x=>x.robot===i)){if(e.wait>0)bar(e.ready,e.start,'#64788b','Waiting');bar(e.start,e.end,e.resource?F.resources[e.resource].color:'#48d5ed',e.label);}
const cursor=document.createElement('span');cursor.className='cursor';track.append(cursor);row.append(lab,track);div.append(row);}}
function draw(state){
 const w=canvas.width,h=canvas.height,theta=Number(by('angle').value)*Math.PI/180,scale=26,sin=Math.sin(theta),cos=Math.cos(theta);
 const p=(x,z,y=0)=>{x-=12;z-=9;return [w/2+(x*cos-z*sin)*scale,h*.52+(x*sin+z*cos)*scale*.48-y*scale];};
 const depth=(x,z)=>(x-12)*sin+(z-9)*cos;
 const polygon=(points,fill,stroke='#152b3c')=>{ctx.beginPath();points.forEach((q,i)=>{const a=p(...q);i?ctx.lineTo(...a):ctx.moveTo(...a);});ctx.closePath();ctx.fillStyle=fill;ctx.fill();if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=1.5;ctx.stroke();}};
 const floor=(x,z,ww,dd,fill,stroke)=>polygon([[x,z],[x+ww,z],[x+ww,z+dd],[x,z+dd]],fill,stroke);
 const line=(points,color,width=2,dash=[])=>{ctx.beginPath();points.forEach((q,i)=>{const a=p(...q);i?ctx.lineTo(...a):ctx.moveTo(...a);});ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);};
 function box(x,z,ww,dd,hh,colors,base=0,heading=0){
 const c=Math.cos(heading),s=Math.sin(heading),corner=(u,v,y)=>[x+u*c-v*s,z+u*s+v*c,y];const a=[corner(-ww/2,-dd/2,base),corner(ww/2,-dd/2,base),corner(ww/2,dd/2,base),corner(-ww/2,dd/2,base)],b=a.map(q=>[q[0],q[1],base+hh]);
 const faces=[0,1,2,3].map(i=>({i,d:(depth(a[i][0],a[i][1])+depth(a[(i+1)%4][0],a[(i+1)%4][1]))/2})).sort((a,b)=>a.d-b.d);
 for(const {i} of faces){let j=(i+1)%4;polygon([a[i],a[j],b[j],b[i]],colors[1],'#132738');}polygon(b,colors[0],'#253d4f');}
 function label(text,x,z,y,color='#e7f2fa'){const q=p(x,z,y);ctx.font='bold 14px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';const width=ctx.measureText(text).width;ctx.fillStyle='#0a1725dd';ctx.fillRect(q[0]-width/2-5,q[1]-10,width+10,20);ctx.fillStyle=color;ctx.fillText(text,q[0],q[1]);}
 ctx.clearRect(0,0,w,h);ctx.fillStyle='#091622';ctx.fillRect(0,0,w,h);
 floor(0,0,24,18,'#243b4c','#5a7789');for(let x=0;x<=24;x+=2)line([[x,0],[x,18]],'#344c5c',1);for(let z=0;z<=18;z+=2)line([[0,z],[24,z]],'#344c5c',1);
 const conflict=new Set(state.conflicts.map(o=>o.resource));floor(7.5,7.8,8,2.4,conflict.has('corridor')?'#8f4043':'#806b43','#ffc46d');floor(19,7.4,4,3.2,conflict.has('handover')?'#8f4043':'#405e47','#a9e677');
 for(let i=0;i<simulated.config.robots;i++){let z=4+3.1*i;floor(1.7,z-1.05,2.6,2.1,'#365361',F.colors[i]);floor(15.8,z-.85,2.4,1.7,'#3b5360',F.colors[i]);for(const phase of F.route(i,simulated.config).filter(e=>e.resource))if(phase.kind!=='return')line(phase.path.map(q=>[...q,.03]),F.colors[i]+'aa',1.8,[7,6]);}
 const solids=[];for(let x of [6,10,14,18])for(let z of [1.4,16.5])solids.push({x,z,draw:()=>{box(x,z,2.8,1.25,2.3,['#718aa1','#455b6e']);box(x,z,2.5,1.08,.14,['#a4bac4','#506d82'],1.15);}});
 solids.push({x:22,z:9,draw:()=>box(22.8,9,1.1,2.5,1.35,['#98b9ad','#4c7a6d'])});
 for(const r of state.robots)solids.push({x:r.x,z:r.z,draw:()=>{const col=r.status==='waiting'?'#f0ca82':r.color;box(r.x,r.z,1.35,.86,.46,[col,'#3e5a69'],0,r.heading);if(r.loaded)box(r.x,r.z,1.0,.73,.60,['#c7d0cd','#899796'],.46,r.heading);label(pad(r.robot),r.x,r.z,r.loaded?1.52:1.0,r.color);}});
 solids.sort((a,b)=>depth(a.x,a.z)-depth(b.x,b.z));for(const s of solids)s.draw();
 label('TRANSFER AISLE',11.5,7.9,.05,'#ffe0a6');label('HANDOVER',21,10.8,.05,'#c7f7b0');label('PICKUP / HOME',3,2,.05);label('WAITING BAYS',16.5,2,.05);
}
function render(){
 const state=F.stateAt(simulated,time);draw(state);by('seek').value=state.time;by('time').textContent=fmt(state.time)+' / '+fmt(simulated.metrics.makespan)+' s';
 document.querySelectorAll('.cursor').forEach(el=>{el.style.left=state.time/simulated.metrics.makespan*100+'%';});
 if(!playing||Math.abs(state.time-lastTextTime)>=.5||time===simulated.metrics.makespan){rows('robotsView',state.robots.map(r=>[pad(r.robot),r.job,r.phase,r.loaded?'Loaded':'Empty',fmt(r.x)+', '+fmt(r.z)]));lastTextTime=state.time;}
 const status=state.completedJobs+'/'+simulated.metrics.jobs+' jobs completed · '+state.robots.filter(r=>r.status==='waiting').length+' waiting · '+state.conflicts.length+' active resource overlaps';
 if(status!==lastStatus){by('status').textContent=status;lastStatus=status;}
}
function stop(){playing=false;by('play').textContent='Play';if(frame!==null){cancelAnimationFrame(frame);frame=null;}}
function animate(ts){if(!playing)return;const dt=Math.min(.1,(ts-previous)/1000);previous=ts;time=Math.min(simulated.metrics.makespan,time+dt*Number(by('rate').value));render();if(time>=simulated.metrics.makespan){stop();render();return;}frame=requestAnimationFrame(animate);}
by('form').addEventListener('submit',e=>{e.preventDefault();calculate();});
by('policy').addEventListener('change',()=>{stop();select();time=0;by('seek').max=simulated.metrics.makespan;renderMetrics();renderTimeline();render();});
by('play').addEventListener('click',()=>{if(playing){stop();render();return;}if(time>=simulated.metrics.makespan)time=0;playing=true;previous=performance.now();by('play').textContent='Pause';frame=requestAnimationFrame(animate);});
by('reset').addEventListener('click',()=>{stop();time=0;render();});by('step').addEventListener('click',()=>{stop();time=Math.min(simulated.metrics.makespan,time+5);render();});
by('seek').addEventListener('input',()=>{stop();time=Number(by('seek').value);render();});by('angle').addEventListener('input',render);
by('export').addEventListener('click',()=>{const blob=new Blob([JSON.stringify({name:'RobotTwin Lab fictional benchmark',reserved,uncoordinated:raw},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='robottwin-synthetic-fleet.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);});
calculate();
})();
