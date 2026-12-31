const assert=require('node:assert/strict');const {test}=require('node:test');const R=require('./replay.js');
test('synthetic sample validates, sorts, and never predicts poses',()=>{
 const s=R.parseJSON(JSON.stringify(R.sample()));assert.equal(s.vehicleIds.length,3);assert.equal(s.frame_id,'fictional-map-v1');
 let v=R.stateAt(s,1000,5000).vehicles;assert.equal(v[0].x_m,2);assert.equal(v[1].status,'unknown');
 v=R.stateAt(s,18000,5000).vehicles;assert.equal(v[2].status,'stale');assert.equal(v[2].x_m,16);assert.equal(v[2].timestamp_ms,12000);
 assert.equal(R.stateAt(s,25001,5000).vehicles[0].status,'stale');assert.equal(R.stateAt(s,25000,5000).vehicles[0].status,'recorded');
});
test('CSV accepts exact headers, quoted commas, CRLF and BOM and sorts unsorted inputs',()=>{
 const csv='\uFEFF'+R.fields.join(',')+'\r\n1000,A,frame,5,6,90,loaded,"wait, recorded"\r\n0,A,frame,1,2,-90,empty,pickup\r\n';
 const s=R.parseCSV(csv);assert.equal(s.records[0].timestamp_ms,0);assert.equal(s.records[0].heading_deg,270);assert.equal(R.stateAt(s,1000).vehicles[0].state,'wait, recorded');
 assert.throws(()=>R.parseCSV(csv.replace('0,A,frame,1','0,A,other,1')),/mixed/);
 assert.throws(()=>R.parseCSV(csv.replace('0,A,frame,1','1000,A,frame,1')),/duplicate/);
 assert.throws(()=>R.parseCSV(csv.replace('1,2,-90','NaN,2,-90')),/numeric/);
});
test('rejects invalid records and timestamps; applies explicit known transform',()=>{
 const s=R.sample();s.records[0].x_m='2';assert.throws(()=>R.normalize(s),/finite/);
 const rec={x_m:2,z_m:3,heading_deg:350},m=R.mapPoint(rec,{scale:2,rotation_deg:90,translate_x_m:10,translate_z_m:20});
 assert.ok(Math.abs(m.x_m-4)<1e-8);assert.ok(Math.abs(m.z_m-24)<1e-8);assert.equal(m.heading_deg,80);
 assert.throws(()=>R.mapPoint(rec,{scale:0}));assert.throws(()=>R.stateAt(R.normalize(R.sample()),-1));
});
