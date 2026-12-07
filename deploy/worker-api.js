// Sites authenticates visitors. This owner-only queue keeps engine credentials server-side.
const json=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
const unpack=row=>row?{...JSON.parse(row.payload),id:row.id,status:row.status}:null;
async function readState(env,key){return env.DB.prepare('SELECT payload,updated_ms FROM engine_state WHERE key=?').bind(key).first();}
async function handleApi(request,env){
 const url=new URL(request.url),p=url.pathname;
 if(!p.startsWith('/v1/quant/')&&!p.startsWith('/_engine/'))return null;
 if(!env.DB)return json({error:'Storage is not configured'},503);
 if(!['GET','POST'].includes(request.method))return json({error:'Method not allowed'},405);
 const internal=p.startsWith('/_engine/');
 if(internal&&(!env.FINOPD_BACKEND_TOKEN||request.headers.get('Authorization')!=='Bearer '+env.FINOPD_BACKEND_TOKEN))return json({error:'Unauthorized'},401);
 const origin=request.headers.get('Origin');
 if(origin&&origin!==url.origin)return json({error:'Origin not allowed'},403);
 let body;
 if(request.method==='POST'){
  if(!request.headers.get('Content-Type')?.includes('application/json'))return json({error:'JSON required'},415);
  const raw=await request.text();if(raw.length>(internal?2000000:32768))return json({error:'Request too large'},413);
  try{body=JSON.parse(raw);}catch{return json({error:'Invalid JSON'},400);}
 }
 if(p==='/_engine/sync'&&request.method==='POST'){
  if(!body.snapshot||!('session' in body.snapshot))return json({error:'Snapshot required'},422);
  const now=Date.now();
  await env.DB.batch([
   env.DB.prepare('INSERT INTO engine_state(key,payload,updated_ms) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,updated_ms=excluded.updated_ms').bind('snapshot',JSON.stringify(body.snapshot),now),
   env.DB.prepare('INSERT INTO engine_state(key,payload,updated_ms) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,updated_ms=excluded.updated_ms').bind('experiments',JSON.stringify(body.experiments||{experiments:[]}),now),
   env.DB.prepare("UPDATE calculation_jobs SET status='failed',payload=?,updated_ms=? WHERE status IN ('queued','running') AND updated_ms<?").bind(JSON.stringify({error:'Engine job expired; submit a new calculation',stage:'failed'}),now,now-1800000)
  ]);
  if(!body.claim)return json({ok:true});
  const job=await env.DB.prepare("UPDATE calculation_jobs SET status='running',updated_ms=? WHERE id=(SELECT id FROM calculation_jobs WHERE status='queued' ORDER BY created_ms LIMIT 1) RETURNING id,request").bind(now).first();
  return json({ok:true,job:job?{id:job.id,request:JSON.parse(job.request)}:null});
 }
 if(/^\/_engine\/jobs\/[a-f0-9]{16}$/.test(p)&&request.method==='POST'){
  if(!['running','complete','failed'].includes(body.status))return json({error:'Invalid job status'},422);
  const id=p.split('/').at(-1);await env.DB.prepare('UPDATE calculation_jobs SET status=?,payload=?,updated_ms=? WHERE id=?').bind(body.status,JSON.stringify({...body,id}),Date.now(),id).run();return json({ok:true});
 }
 if(internal)return json({error:'Not found'},404);
 if(p==='/v1/quant/status'&&request.method==='GET'){
  const row=await readState(env,'snapshot');const snapshot=row?JSON.parse(row.payload):{session:null,latest:null,universe:[],engine_version:'awaiting engine',markets:['US']};
  const jobs=await env.DB.prepare("SELECT id,status,payload FROM calculation_jobs WHERE status IN ('queued','running') ORDER BY created_ms").all();
  return json({...snapshot,engine_connected:!!row&&Date.now()-row.updated_ms<90000,heartbeat_at:row?new Date(row.updated_ms).toISOString():null,running:jobs.results.map(unpack)});
 }
 if(p==='/v1/quant/experiments'&&request.method==='GET'){const r=await readState(env,'experiments');return json(r?JSON.parse(r.payload):{experiments:[]});}
 if(/^\/v1\/quant\/jobs\/[a-f0-9]{16}$/.test(p)&&request.method==='GET'){
  const r=await env.DB.prepare('SELECT id,status,payload FROM calculation_jobs WHERE id=?').bind(p.split('/').at(-1)).first();return r?json(unpack(r)):json({error:'Calculation not found'},404);
 }
 if(p==='/v1/quant/calculate'&&request.method==='POST'){
  const row=await readState(env,'snapshot');if(!row||Date.now()-row.updated_ms>90000)return json({error:'Calculation engine is offline. Last saved results remain available.'},503);
  const now=Date.now(),id=crypto.randomUUID().replaceAll('-','').slice(0,16),job={id,status:'queued',stage:'queued',progress:0,message:'Waiting for calculation engine',created_at:new Date(now).toISOString()};
  const result=await env.DB.prepare("INSERT INTO calculation_jobs(id,status,request,payload,created_ms,updated_ms) SELECT ?,'queued',?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM calculation_jobs WHERE status IN ('queued','running'))").bind(id,JSON.stringify(body),JSON.stringify(job),now,now).run();
  return result.meta.changes?json(job,202):json({error:'A calculation is already running'},409);
 }
 return json({error:'Not found'},404);
}
export {handleApi};
