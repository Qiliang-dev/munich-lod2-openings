/* Dependency-free DOM/canvas API contract smoke test of actual scripts in index.html.
   A real browser rendering test remains separately required. */
const assert=require('node:assert/strict');
const fs=require('node:fs');const vm=require('node:vm');const path=require('node:path');
const {test}=require('node:test');
test('offline entry initializes, redraws, switches policy, seeks, computes and exports',async()=>{
 const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
 class E{constructor(){this.children=[];this.style={};this.events={};this.value='';this.textContent='';this.width=1000;this.height=625;}
 append(...nodes){this.children.push(...nodes);}replaceChildren(){this.children=[];}
 addEventListener(name,fn){this.events[name]=fn;}click(){this.events.click?.({preventDefault(){}});} fire(e){this.events[e]?.({preventDefault(){}});}
 set innerHTML(v){assert.equal(v,'');this.children=[];}getContext(){return canvas;} }
 let drawCalls=0,download=null,frames=new Map(),seq=0;
 const canvas={measureText:s=>({width:s.length*8})};for(const k of ['beginPath','lineTo','moveTo','closePath','fill','stroke','setLineDash','clearRect','fillRect','fillText'])canvas[k]=()=>{drawCalls++;};
 const map={};
 for(const m of html.matchAll(/<([\w-]+)[^>]*\sid="([^"]+)"[^>]*>/g)){const el=new E(),v=m[0].match(/\bvalue="([^"]+)"/);if(v)el.value=v[1]; map[m[2]]=el;}
 map.policy.value='reserved';map.rate.value='5';map.seek.value='0';map.angle.value='35';
 const document={getElementById:id=>{assert.ok(map[id],id);return map[id];},createElement:()=>new E(),querySelectorAll:q=>{assert.equal(q,'.cursor');return map.timeline.children.flatMap(r=>r.children[1].children.filter(c=>c.className==='cursor'));}};
 const context=vm.createContext({document,performance:{now:()=>0},requestAnimationFrame:fn=>{frames.set(++seq,fn);return seq;},cancelAnimationFrame:id=>frames.delete(id),Blob,URL:{createObjectURL:blob=>{download=blob;return 'blob:test';},revokeObjectURL(){}},setTimeout:fn=>fn()});
 for(const m of html.matchAll(/<script src="([^"]+)"><\/script>/g))vm.runInContext(fs.readFileSync(path.join(__dirname,m[1]),'utf8'),context,{filename:m[1]});
 assert.ok(drawCalls>50);assert.match(map.status.textContent,/0\/6 jobs completed/);
 assert.equal(map.robotsView.children.length,3); assert.equal(map.timeline.children.length,3);
 map.step.click();assert.match(map.time.textContent,/5\.0/);
 map.policy.value='uncoordinated';map.policy.fire('change');map.seek.value='15';map.seek.fire('input');
 assert.match(map.status.textContent,/[1-9] active resource overlaps/);
 map.angle.value='80';const before=drawCalls;map.angle.fire('input');assert.ok(drawCalls>before);
 map.play.click();assert.equal(map.play.textContent,'Pause');assert.equal(frames.size,1);
 map.play.click();assert.equal(map.play.textContent,'Play');assert.equal(frames.size,0);
 map.robots.value='4';map.jobs.value='3';map.form.fire('submit');assert.match(map.status.textContent,/0\/12 jobs completed/);
 map.export.click();const data=JSON.parse(await download.text());assert.equal(data.reserved.metrics.jobs,12);assert.equal(data.reserved.overlaps.length,0);assert.ok(data.uncoordinated.overlaps.length>0);
 map.policy.value='reserved';map.policy.fire('change');map.seek.value=map.seek.max;map.seek.fire('input');assert.match(map.status.textContent,/12\/12 jobs completed/);
});
