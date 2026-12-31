(function(){
'use strict';const R=RobotTwinReplay,by=id=>document.getElementById(id),canvas=by('scene'),ctx=canvas.getContext('2d'),colors=['#48d5ed','#a9e677','#dd9df8','#ffad61','#ff8585','#c6bd73','#a8bfff'];
let history=null,clock=0,staleMs=5000,tf=R.transform(),frame=null,playing=false,last=0,positions=[],tracks=new Map(),lastSummary='',lastTableTime=-Infinity;
function stop(){playing=false;by('play').textContent='Play';if(frame!==null){cancelAnimationFrame(frame);frame=null;}}
function end(){return Math.max(1000,history.end-history.start+staleMs+1000);}
function install(h,label){stop();history=h;clock=0;by('fileInfo').textContent=label+' · '+history.records.length+' records · '+history.vehicleIds.length+' vehicles · frame '+history.frame_id+' · '+history.timestamp_origin+(history.synthetic?' · FICTIONAL':' · provenance not verified');by('err').textContent='';by('seek').max=end();reproject();render();}
function reproject(){positions=history.records.map(r=>({...r,...R.mapPoint(r,tf)}));tracks=new Map();for(const r of positions){if(!tracks.has(r.vehicle_id))tracks.set(r.vehicle_id,[]);tracks.get(r.vehicle_id).push(r);}lastTableTime=-Infinity;}
function sample(){install(R.normalize(R.sample()),'Built-in synthetic history');}
function dataTime(t){return history.timestamp_origin==='unix_ms'?new Date(t).toISOString():t+' ms';}
function rows(vals){by('states').replaceChildren();for(const list of vals){const tr=document.createElement('tr');for(const v of list){const td=document.createElement('td');td.textContent=v;tr.append(td);}by('states').append(tr);}}
function draw(s){const w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);ctx.fillStyle='#091622';ctx.fillRect(0,0,w,h);
 let minX=Infinity,maxX=-Infinity,minZ=Infinity,maxZ=-Infinity;for(const p of positions){minX=Math.min(minX,p.x_m);maxX=Math.max(maxX,p.x_m);minZ=Math.min(minZ,p.z_m);maxZ=Math.max(maxZ,p.z_m);}
 const spanX=Math.max(2,maxX-minX),spanZ=Math.max(2,maxZ-minZ),scale=Math.min((w-120)/spanX,(h-100)/spanZ);
 const p=(x,z)=>[w/2+(x-(minX+maxX)/2)*scale,h/2-(z-(minZ+maxZ)/2)*scale];
 const nice=Math.pow(10,Math.floor(Math.log10(Math.max(spanX,spanZ)/6)));
 ctx.strokeStyle='#253b4c';ctx.fillStyle='#a9bdce';ctx.lineWidth=1;ctx.font='12px system-ui';ctx.textAlign='left';
 for(let i=0;i<=Math.ceil(spanX/nice)+2&&i<80;i++){const x=Math.floor(minX/nice)*nice+i*nice,[xp]=p(x,minZ);ctx.beginPath();ctx.moveTo(xp,30);ctx.lineTo(xp,h-30);ctx.stroke();ctx.fillText(x.toFixed(2),xp+3,h-10);}
 for(let i=0;i<=Math.ceil(spanZ/nice)+2&&i<80;i++){const z=Math.floor(minZ/nice)*nice+i*nice,[,yp]=p(minX,z);ctx.beginPath();ctx.moveTo(30,yp);ctx.lineTo(w-30,yp);ctx.stroke();ctx.fillText(z.toFixed(2),4,yp);}
 for(const [i,id] of history.vehicleIds.entries()){const col=colors[i%colors.length];let started=false;ctx.beginPath();ctx.setLineDash([6,5]);ctx.strokeStyle=col+'88';ctx.lineWidth=1.5;const points=tracks.get(id),stride=Math.max(1,Math.ceil(points.length/1000));for(let j=0;j<points.length;j+=stride){const r=points[j];if(r.timestamp_ms>s.timestamp_ms)break;const q=p(r.x_m,r.z_m);started?ctx.lineTo(...q):ctx.moveTo(...q);started=true;}ctx.stroke();ctx.setLineDash([]);
 const v=s.vehicles.find(x=>x.vehicle_id===id);if(!v||v.status==='unknown')continue;const [x,y]=p(v.x_m,v.z_m),theta=v.heading_deg*Math.PI/180;ctx.fillStyle=col;ctx.strokeStyle=v.status==='stale'?'#ffbf74':col;ctx.lineWidth=3;ctx.beginPath();ctx.arc(x,y,8,0,Math.PI*2);v.status==='stale'?ctx.stroke():ctx.fill();ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+Math.cos(theta)*16,y-Math.sin(theta)*16);ctx.stroke();ctx.fillStyle='#f0f7ff';ctx.font='bold 14px system-ui';ctx.fillText(id+(v.status==='stale'?' · stale':''),x+11,y-11);
 }}
function render(){const s=R.stateAt(history,clock,staleMs,tf);draw(s);by('seek').value=clock;by('time').textContent=(clock/1000).toFixed(1)+' s · '+dataTime(s.timestamp_ms);
 const counts={recorded:0,stale:0,unknown:0};for(const v of s.vehicles)counts[v.status]++;
 const msg=counts.recorded+' recorded · '+counts.stale+' stale · '+counts.unknown+' no record yet · OFFLINE HISTORY (not live)';if(msg!==lastSummary){by('summary').textContent=msg;lastSummary=msg;}
 if(!playing||Math.abs(clock-lastTableTime)>=500||clock===end()){lastTableTime=clock;rows(s.vehicles.map(v=>v.status==='unknown'?[v.vehicle_id,'No record yet','—','—','—','Unknown','—']:[v.vehicle_id,v.status+' ('+(v.age_ms/1000).toFixed(1)+' s)',dataTime(v.timestamp_ms),v.x_m.toFixed(2)+', '+v.z_m.toFixed(2),v.heading_deg.toFixed(1)+'°',v.load,v.state]));}}
function animate(ts){if(!playing)return;clock=Math.min(end(),Math.round(clock+Math.min(100,ts-last)*Number(by('rate').value)));last=ts;render();if(clock>=end()){stop();return;}frame=requestAnimationFrame(animate);}
function save(name,body,type){const url=URL.createObjectURL(new Blob([body],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
by('importer').addEventListener('submit',async e=>{e.preventDefault();const f=by('file').files[0];try{if(!f)throw new Error('Choose a local JSON or CSV file');if(f.size>20*1024*1024)throw new Error('File limit is 20 MB');const text=await f.text();const h=f.name.toLowerCase().endsWith('.csv')?R.parseCSV(text,by('origin').value):f.name.toLowerCase().endsWith('.json')?R.parseJSON(text):(()=>{throw new Error('Use .json or .csv extension');})();install(h,'Local file: '+f.name);}catch(err){by('err').textContent=err.message+'; previous replay retained.';}});
by('mapForm').addEventListener('submit',e=>{e.preventDefault();try{const candidate=R.transform({scale:Number(by('scale').value),rotation_deg:Number(by('rotation').value),translate_x_m:Number(by('dx').value),translate_z_m:Number(by('dz').value)}),s=Number(by('stale').value)*1000;if(!Number.isFinite(s)||s<0||s>86400000)throw new Error('Invalid stale threshold');tf=candidate;staleMs=s;clock=Math.min(clock,end());by('seek').max=end();by('err').textContent='';reproject();render();}catch(err){by('err').textContent=err.message;}});
by('sample').addEventListener('click',sample);by('sampleJSON').addEventListener('click',()=>save('fictional-history.json',JSON.stringify(R.sample(),null,2),'application/json'));
by('sampleCSV').addEventListener('click',()=>{const doc=R.sample(),csv=[R.fields.join(','),...doc.records.map(r=>R.fields.map(k=>k==='frame_id'?doc.frame_id:r[k]).join(','))].join('\n');save('fictional-history.csv',csv,'text/csv');});
by('play').addEventListener('click',()=>{if(playing){stop();return;}if(clock>=end())clock=0;playing=true;last=performance.now();by('play').textContent='Pause';frame=requestAnimationFrame(animate);});
by('seek').addEventListener('input',()=>{stop();clock=Number(by('seek').value);render();});by('reset').addEventListener('click',()=>{stop();clock=0;render();});by('step').addEventListener('click',()=>{stop();clock=Math.min(end(),clock+1000);render();});
sample();
})();
