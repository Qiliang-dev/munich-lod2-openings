/* RobotTwin Lab offline history, no telemetry transport or control. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.RobotTwinReplay=api;})(typeof globalThis==='object'?globalThis:this,()=>{
'use strict';
const fields=['timestamp_ms','vehicle_id','frame_id','x_m','z_m','heading_deg','load','state'];
const MAX_RECORDS=100000;
const finite=(v,label)=>{if(typeof v!=='number'||!Number.isFinite(v))throw new Error(label+' must be finite');return v;};
const str=(v,label,max=128)=>{if(typeof v!=='string'||!v.trim()||v.length>max||/[\x00-\x1f]/.test(v))throw new Error(label+' must be nonempty text (max '+max+')');return v.trim();};
const number=(s,label)=>{if(!s.trim()||!/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$/.test(s.trim()))throw new Error(label+' must be numeric');return finite(Number(s),label);};
function normalize(doc){
 if(!doc||doc.schema!==1||!Array.isArray(doc.records)||!doc.records.length||doc.records.length>MAX_RECORDS)throw new Error('schema=1, records 1–'+MAX_RECORDS+' required');
 const origin=doc.timestamp_origin;if(!['elapsed_ms','unix_ms'].includes(origin))throw new Error('timestamp_origin must be elapsed_ms or unix_ms');
 const frame=str(doc.frame_id,'frame_id'),seen=new Map(),vehicles=new Map();
 const records=doc.records.map((r,i)=>{
  const t=finite(r.timestamp_ms,'timestamp_ms at '+i);if(!Number.isSafeInteger(t)||t<0||t>8640000000000000-86401000)throw new Error('timestamp_ms must be nonnegative safe integer and valid for origin');
  const id=str(r.vehicle_id,'vehicle_id');if(r.frame_id!==undefined&&str(r.frame_id,'frame_id')!==frame)throw new Error('mixed map frames are not supported');
  const x=finite(r.x_m,'x_m'),z=finite(r.z_m,'z_m'),heading=finite(r.heading_deg,'heading_deg');
  if(Math.abs(x)>1000000||Math.abs(z)>1000000||Math.abs(heading)>360000)throw new Error('coordinates/heading exceed replay limits');
  if(!['loaded','empty','unknown'].includes(r.load))throw new Error('load must be loaded, empty or unknown');
  const state=str(r.state,'state',256);
  if(!seen.has(id))seen.set(id,new Set());if(seen.get(id).has(t))throw new Error('duplicate timestamp for vehicle '+id);seen.get(id).add(t);
  return {timestamp_ms:t,vehicle_id:id,x_m:x,z_m:z,heading_deg:((heading%360)+360)%360,load:r.load,state};
 }).sort((a,b)=>a.timestamp_ms-b.timestamp_ms||a.vehicle_id.localeCompare(b.vehicle_id));
 for(const r of records){if(!vehicles.has(r.vehicle_id))vehicles.set(r.vehicle_id,[]);vehicles.get(r.vehicle_id).push(r);}
 if(vehicles.size>200)throw new Error('Maximum 200 vehicles per replay');
 return {schema:1,timestamp_origin:origin,frame_id:frame,synthetic:doc.synthetic===true,records,vehicles,vehicleIds:[...vehicles.keys()].sort(),start:records[0].timestamp_ms,end:records.at(-1).timestamp_ms};
}
function csvRows(text){let rows=[],row=[],field='',quoted=false,closed=false;
 for(let i=0;i<text.length;i++){const c=text[i];if(quoted){if(c==='"'){if(text[i+1]==='"'){field+='"';i++;}else{quoted=false;closed=true;}}else field+=c;continue;}
 if(closed&&c!==','&&c!=='\n'&&c!=='\r')throw new Error('Unexpected text after quoted CSV field');
 if(c==='"'&&!field&&!closed){quoted=true;continue;}if(c==='"')throw new Error('Unexpected quote in CSV');
 if(c===','){row.push(field);field='';closed=false;}else if(c==='\n'||c==='\r'){if(c==='\r'&&text[i+1]==='\n')i++;row.push(field);if(row.some(s=>s.trim()))rows.push(row);row=[];field='';closed=false;}else field+=c;
 }if(quoted)throw new Error('Unclosed quoted CSV field');row.push(field);if(row.some(s=>s.trim()))rows.push(row);return rows;}
function parseCSV(input,origin='elapsed_ms'){const rows=csvRows(input.replace(/^\uFEFF/,''));if(rows.length<2)throw new Error('CSV needs header and rows');const header=rows.shift().map(x=>x.trim());if(header.length!==fields.length||fields.some(x=>!header.includes(x))||new Set(header).size!==header.length)throw new Error('CSV headers required: '+fields.join(', '));
 const records=rows.map((r,i)=>{if(r.length!==header.length)throw new Error('Incorrect CSV column count at row '+(i+2));const a=Object.fromEntries(header.map((h,j)=>[h,r[j].trim()]));for(const k of ['timestamp_ms','x_m','z_m','heading_deg'])a[k]=number(a[k],k);return a;});
 return normalize({schema:1,timestamp_origin:origin,frame_id:records[0].frame_id,records});
}
function parseJSON(text){return normalize(JSON.parse(text.replace(/^\uFEFF/,'')));}
function transform(cfg={}){const scale=finite(cfg.scale??1,'scale'),rotation=finite(cfg.rotation_deg??0,'rotation_deg'),dx=finite(cfg.translate_x_m??0,'translate_x_m'),dz=finite(cfg.translate_z_m??0,'translate_z_m');if(scale<=0||scale>1e6||Math.abs(dx)>1e8||Math.abs(dz)>1e8)throw new Error('transform outside supported range');return {scale,rotation_deg:rotation,translate_x_m:dx,translate_z_m:dz};}
function mapPoint(r,cfg={}){const c=transform(cfg),theta=c.rotation_deg*Math.PI/180,cos=Math.cos(theta),sin=Math.sin(theta);return {x_m:c.scale*(cos*r.x_m-sin*r.z_m)+c.translate_x_m,z_m:c.scale*(sin*r.x_m+cos*r.z_m)+c.translate_z_m,heading_deg:((r.heading_deg+c.rotation_deg)%360+360)%360};}
function upperBound(records,t){let a=0,b=records.length;while(a<b){const m=(a+b)>>1;if(records[m].timestamp_ms<=t)a=m+1;else b=m;}return a;}
function stateAt(replay,relativeMs,staleMs=5000,cfg={}){
 finite(relativeMs,'relativeMs');finite(staleMs,'staleMs');if(relativeMs<0||staleMs<0)throw new Error('timestamps and stale threshold must be >=0');
 const t=replay.start+relativeMs;if(!Number.isFinite(t))throw new Error('invalid time');transform(cfg);
 const vehicles=replay.vehicleIds.map(id=>{const es=replay.vehicles.get(id),i=upperBound(es,t)-1;if(i<0)return {vehicle_id:id,status:'unknown',reason:'No record at this time'};
 const r=es[i],age=t-r.timestamp_ms;return {...r,...mapPoint(r,cfg),age_ms:age,status:age>staleMs?'stale':'recorded'};});
 return {timestamp_ms:t,relative_ms:relativeMs,vehicles};
}
function sample(){const records=[];const routes=[[[2,4],[8,8],[14,8],[20,12],[12,8],[2,4]],[[2,13],[8,9],[14,9],[20,12],[12,9],[2,13]],[[5,15],[9,9],[16,8],[20,12],[13,13],[5,15]]];
 for(let i=0;i<routes.length;i++)for(let j=0;j<routes[i].length;j++){if(i===2&&j>2)continue;const [x,z]=routes[i][j];records.push({timestamp_ms:i*2000+j*4000,vehicle_id:'DEMO-'+(i+1),x_m:x,z_m:z,heading_deg:j<3?0:180,load:j===1||j===2?'loaded':'empty',state:j===0?'pickup':j===3?'handover':j===5?'complete':'travel'});}
 return {schema:1,timestamp_origin:'elapsed_ms',frame_id:'fictional-map-v1',synthetic:true,records};}
return {fields,normalize,parseJSON,parseCSV,transform,mapPoint,stateAt,sample};
});
