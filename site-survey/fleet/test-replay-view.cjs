const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');const path=require('node:path');const {test}=require('node:test');
test('actual replay entry scripts: sample, stale seek, local file import, failed import, transform, download',async()=>{
 const html=fs.readFileSync(path.join(__dirname,'replay.html'),'utf8');
 class E{constructor(){this.children=[];this.events={};this.value='';this.textContent='';this.width=1000;this.height=520;this.files=[];}
 append(...nodes){this.children.push(...nodes);}replaceChildren(){this.children=[];}addEventListener(e,fn){this.events[e]=fn;}click(){return this.events.click?.({preventDefault(){}});} fire(e){return this.events[e]?.({preventDefault(){}});}getContext(){return canvas;}}
 let drawCalls=0,downloads=[];
 const canvas={};for(const k of ['beginPath','lineTo','moveTo','arc','closePath','fill','stroke','setLineDash','clearRect','fillRect','fillText'])canvas[k]=()=>{drawCalls++;};
 const map={};for(const m of html.matchAll(/<([\w-]+)[^>]*\sid="([^"]+)"[^>]*>/g)){const el=new E(),v=m[0].match(/\bvalue="([^"]+)"/);if(v)el.value=v[1];map[m[2]]=el;}
 map.origin.value='elapsed_ms';map.rate.value='5';
 const document={getElementById:id=>{assert.ok(map[id],id);return map[id];},createElement:()=>new E()};
 const context=vm.createContext({document,performance:{now:()=>0},requestAnimationFrame:()=>1,cancelAnimationFrame:()=>{},Blob,URL:{createObjectURL:blob=>{downloads.push(blob);return 'blob:test';},revokeObjectURL(){}},setTimeout:f=>f()});
 for(const m of html.matchAll(/<script src="([^"]+)"><\/script>/g))vm.runInContext(fs.readFileSync(path.join(__dirname,m[1]),'utf8'),context,{filename:m[1]});
 assert.match(map.fileInfo.textContent,/FICTIONAL/);assert.match(map.summary.textContent,/2 no record yet/);assert.ok(drawCalls>10);
 map.seek.value='18000';map.seek.fire('input');assert.match(map.summary.textContent,/1 stale/);
 map.sampleJSON.click();map.sampleCSV.click();assert.equal(downloads.length,2);
 const csv=await downloads[1].text();map.file.files=[{size:csv.length,name:'local.csv',text:async()=>csv}];await map.importer.fire('submit');
 assert.match(map.fileInfo.textContent,/Local file: local.csv/);assert.equal(map.err.textContent,'');
 map.file.files=[{size:5,name:'bad.json',text:async()=>'bad!!'}];await map.importer.fire('submit');assert.match(map.err.textContent,/previous replay retained/);assert.match(map.fileInfo.textContent,/local.csv/);
 map.rotation.value='90';map.scale.value='2';map.dx.value='10';map.dz.value='20';map.mapForm.fire('submit');assert.equal(map.err.textContent,'');assert.equal(map.states.children[0].children[3].textContent,'2.00, 24.00');
 map.play.click();assert.equal(map.play.textContent,'Pause');map.play.click();assert.equal(map.play.textContent,'Play');
});
