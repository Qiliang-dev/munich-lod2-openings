const assert=require('node:assert/strict');
const {test}=require('node:test');
const F=require('./fleet.js');
test('uncoordinated demand overlaps; reservations never overlap declared resources',()=>{
 const raw=F.solve({},'uncoordinated'),reserved=F.solve({},'reserved');
 assert.ok(raw.overlaps.length>0);assert.equal(reserved.overlaps.length,0);assert.ok(reserved.metrics.totalWait>0);
 assert.equal(raw.metrics.jobs,reserved.metrics.jobs);assert.ok(reserved.metrics.makespan>raw.metrics.makespan);
 assert.deepEqual(F.solve({},'reserved'),reserved);
});
test('all supported fleet and task sizes preserve precedence and exact job completion',()=>{
 for(let robots=1;robots<=4;robots++)for(let jobsPerRobot of [1,3,10]){
 const s=F.solve({robots,jobsPerRobot,speed:.5,dwell:60,stagger:2});
 assert.equal(s.overlaps.length,0);assert.equal(s.events.length,robots*jobsPerRobot*4);
 for(let i=0;i<robots;i++){
 const es=s.events.filter(e=>e.robot===i);assert.equal(es.length,jobsPerRobot*4);
 es.forEach((e,j)=>{assert.ok(e.end>e.start); assert.ok(e.start>=e.ready);if(j)assert.equal(e.ready,es[j-1].end);});
 }
 assert.equal(F.stateAt(s,s.metrics.makespan).completedJobs,robots*jobsPerRobot); assert.equal(F.stateAt(s,s.metrics.makespan-1e-9).completedJobs,robots*jobsPerRobot);
 }
});
test('one robot needs no coordination, all resource occupancy bounded',()=>{
 const a=F.solve({robots:1}),b=F.solve({robots:1},'uncoordinated');
 assert.equal(a.metrics.totalWait,0);assert.equal(a.metrics.makespan,b.metrics.makespan);
 for(const r of a.metrics.resources)assert.ok(r.occupancy<=1&&r.occupancy>=0);
});
test('exact boundaries are non-conflicting and invalid input rejected',()=>{
 assert.equal(F.checkIntervals([{robot:0,resource:'corridor',start:0,end:1},{robot:1,resource:'corridor',start:1,end:2}]).length,0);
 assert.throws(()=>F.solve({robots:0}));assert.throws(()=>F.solve({speed:NaN}));assert.throws(()=>F.solve({},'x'));
});
test('playback retains cargo until handover dwell, then returns empty',()=>{
 const s=F.solve({robots:1,jobsPerRobot:1});
 const h=s.events.find(e=>e.kind==='handover');assert.equal(F.stateAt(s,h.start).robots[0].loaded,true);
 assert.equal(F.stateAt(s,h.start+h.travel+h.dwell+.1).robots[0].loaded,false);
 assert.equal(F.stateAt(s,s.metrics.makespan).robots[0].status,'complete');
});
