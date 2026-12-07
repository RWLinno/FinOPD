import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {handleApi} from './worker-api.js';
const db=new DatabaseSync(':memory:');
db.exec(fs.readFileSync(new URL('./drizzle/0000_mixed_eddie_brock.sql',import.meta.url),'utf8').replaceAll('--> statement-breakpoint',''));
const DB={
 prepare(sql){
  const statement=db.prepare(sql);
  const bound=(args)=>({
   first:async()=>statement.get(...args)||null,
   all:async()=>({results:statement.all(...args)}),
   run:async()=>({meta:{changes:Number(statement.run(...args).changes)}})
  });
  return {...bound([]),bind:(...args)=>bound(args)};
 },
 batch:async calls=>Promise.all(calls.map(c=>c.run()))
};
const env={DB,FINOPD_BACKEND_TOKEN:'test-only'};
async function call(path,body,secret=false){const headers={'Content-Type':'application/json'};if(secret)headers.Authorization='Bearer test-only';return handleApi(new Request('https://example.test'+path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined}),env);}
assert.equal((await (await call('/v1/quant/status')).json()).engine_connected,false);
assert.equal((await call('/v1/quant/calculate',{})).status,503);
const sync={snapshot:{session:'2026-12-04',latest:null,universe:['AAA','BBB']},experiments:{experiments:[]},claim:false};
assert.equal((await call('/_engine/sync',sync)).status,401);
assert.equal((await call('/_engine/sync',sync,true)).status,200);
assert.equal((await (await call('/v1/quant/status')).json()).engine_connected,true);
const job=await (await call('/v1/quant/calculate',{symbols:['AAA','BBB']})).json();assert.match(job.id,/^[a-f0-9]{16}$/);
assert.equal((await call('/v1/quant/calculate',{})).status,409);
const claimed=await (await call('/_engine/sync',{...sync,claim:true},true)).json();assert.equal(claimed.job.id,job.id);
await call('/_engine/jobs/'+job.id,{status:'complete',progress:1,result:{calculation_id:'test-fixture'}},true);
assert.equal((await (await call('/v1/quant/jobs/'+job.id)).json()).status,'complete');
db.exec('UPDATE engine_state SET updated_ms=0');assert.equal((await call('/v1/quant/calculate',{})).status,503);
console.log('PASS: persistent queue, authentication, claim, completion and offline gate');
