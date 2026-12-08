// Provider credentials and factor formulas never enter this Worker or browser.
const marketJson=(v,s=200)=>Response.json(v,{status:s,headers:{'Cache-Control':'no-store'}});
const marketJob=r=>r?{...JSON.parse(r.payload),id:r.id,status:r.status}:null;
const marketExchange={NASDAQ:'XNAS',NYSE:'XNYS',AMEX:'XASE',ARCA:'ARCX',CBOE:'BATS',OTC:'OOTC'};
const marketSymbol=s=>typeof s==='string'&&/^[A-Z0-9][A-Z0-9.\-^/$]{0,24}$/.test(s);
const publicationPick=(value,keys)=>Object.fromEntries(keys.filter(k=>value?.[k]!==undefined).map(k=>[k,value[k]]));
function publicationSymbol(value){return {...publicationPick(value,['symbol','name','exchange','kind','sector','status','market_cap']),quote:publicationPick(value.quote,['price','change_pct','as_of']),forecast:publicationPick(value.forecast,['expected_return','low_return','high_return','session','model','quality','rank_ic'])};}
async function marketState(env,key){const r=await env.DB.prepare('SELECT payload,updated_ms FROM engine_state WHERE key=?').bind(key).first();return r?{value:JSON.parse(r.payload),updated:r.updated_ms}:null;}
async function handleMarket(request,env){
 const u=new URL(request.url),p=u.pathname,internal=p==='/_engine/market/sync';
 if(!p.startsWith('/v1/market/')&&!internal)return null;
 if(!env.DB)return marketJson({error:'Storage unavailable'},503);
 if(!['GET','POST'].includes(request.method))return marketJson({error:'Method not allowed'},405);
 if(internal&&(!env.FINOPD_BACKEND_TOKEN||request.headers.get('Authorization')!=='Bearer '+env.FINOPD_BACKEND_TOKEN))return marketJson({error:'Unauthorized'},401);
 if(request.headers.get('Origin')&&request.headers.get('Origin')!==u.origin)return marketJson({error:'Origin not allowed'},403);
 let body={};if(request.method==='POST'){
  if(!request.headers.get('Content-Type')?.includes('application/json'))return marketJson({error:'JSON required'},415);
  const raw=await request.text();if(raw.length>(internal?2000000:32768))return marketJson({error:'Request too large'},413);
  try{body=JSON.parse(raw);}catch{return marketJson({error:'Invalid JSON'},400);}
 }
 const now=Date.now();
 if(internal){
  if(!body.status||!Array.isArray(body.changes)||body.changes.length>240||!Array.isArray(body.jobs)||body.jobs.length>50)return marketJson({error:'Invalid synchronization payload'},422);
  const operations=[];
  // Twelve rows keep each statement below D1's 100-bind parameter limit.
  for(let i=0;i<body.changes.length;i+=12){
   const part=body.changes.slice(i,i+12),values=[];
   for(const c of part){if(!['symbol','detail'].includes(c.kind)||!marketSymbol(c.key))return marketJson({error:'Invalid entity'},422);const d=c.payload;values.push(c.kind,c.key,JSON.stringify(d),c.key,d.name||'',d.exchange||'',d.kind||'',now);}
   operations.push(env.DB.prepare('INSERT INTO market_entities(kind,key,payload,symbol,name,exchange,category,updated_ms) VALUES '+part.map(()=>'(?,?,?,?,?,?,?,?)').join(',')+' ON CONFLICT(kind,key) DO UPDATE SET payload=excluded.payload,symbol=excluded.symbol,name=excluded.name,exchange=excluded.exchange,category=excluded.category,updated_ms=excluded.updated_ms').bind(...values));
  }
  operations.push(env.DB.prepare('INSERT INTO engine_state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,updated_ms=excluded.updated_ms').bind('market_snapshot',JSON.stringify(body.status),now));
  const seq=Math.max(Number(body.after)||0,...body.changes.map(c=>Number(c.seq)||0));
  operations.push(env.DB.prepare('INSERT INTO engine_state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,updated_ms=excluded.updated_ms').bind('market_cursor',JSON.stringify(seq),now));
  for(const j of body.jobs){if(!/^[a-f0-9]{16}$/.test(j.id))continue;operations.push(env.DB.prepare("UPDATE market_jobs SET status=?,payload=?,updated_ms=? WHERE id=? AND status!='cancelled'").bind(j.status,JSON.stringify(j),now,j.id));}
  // Bound a batch to stay within the request's query budget.
  for(let i=0;i<operations.length;i+=35)await env.DB.batch(operations.slice(i,i+35));
  const jobs=await env.DB.prepare("SELECT id,status,request FROM market_jobs WHERE status IN ('queued','running','cancelled') ORDER BY created_ms DESC LIMIT 50").all();
  const watchlist=await marketState(env,'market_watchlist');
  return marketJson({ok:true,cursor:seq,jobs:jobs.results.map(j=>({id:j.id,status:j.status,request:JSON.parse(j.request)})),watchlist:watchlist?.value,watchlist_updated:watchlist?.updated});
 }
 // A bounded projection for the private Site's unattended publisher. Path
 // pagination avoids query-dependent bot filtering at the hosting edge.
 // Site authentication still applies, and only GET is accepted here.
 const publicationPage=p.match(/^\/v1\/market\/publication\/(\d{1,3})$/);
 if(publicationPage&&request.method!=='GET')return marketJson({error:'Method not allowed'},405);
 if(publicationPage&&request.method==='GET'){
  const offset=Number(publicationPage[1])*1000;
  const [count,rows]=await env.DB.batch([env.DB.prepare("SELECT count(*) total FROM market_entities WHERE kind='symbol'"),env.DB.prepare("SELECT payload FROM market_entities WHERE kind='symbol' ORDER BY symbol LIMIT 1000 OFFSET ?").bind(offset)]);
  return marketJson({total:count.results[0].total,items:rows.results.map(r=>publicationSymbol(JSON.parse(r.payload)))});
 }
 if(p==='/v1/market/status'&&request.method==='GET'){
  const row=await marketState(env,'market_snapshot');const watch=await marketState(env,'market_watchlist');
  const directory=await env.DB.prepare("SELECT count(*) total,sum(category='stock') equities,sum(category='etf') etfs FROM market_entities WHERE kind='symbol'").first();
  const status=row?.value||{session:null,universe:{},coverage:{predicted:0,pending:0,stale:0,failed:0},providers:[],jobs:[],watchlist:[]};
  return marketJson({...status,universe:{...status.universe,hosted_total:directory.total},watchlist:watch?.value?.symbols||status.watchlist,engine_connected:!!row&&now-row.updated<90000,heartbeat_at:row?new Date(row.updated).toISOString():null});
 }
 if(p==='/v1/market/universe'&&request.method==='GET'){
  const q=(u.searchParams.get('q')||'').slice(0,100),kind=u.searchParams.get('kind')||'stock',ex=u.searchParams.get('exchange')||'';const args=[],where=["kind='symbol'"];
  if(q){where.push("(symbol LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\')");const pat='%'+q.replaceAll('\\','\\\\').replaceAll('%','\\%').replaceAll('_','\\_')+'%';args.push(pat,pat);}
  if(kind!=='all'){where.push('category=?');args.push(kind);}
  if(ex){where.push('exchange=?');args.push(marketExchange[ex]||ex);}
  const sort={symbol:'symbol',forecast:"json_extract(payload,'$.forecast.expected_return') DESC NULLS LAST,symbol",market_cap:"json_extract(payload,'$.market_cap') DESC NULLS LAST,symbol"}[u.searchParams.get('sort')]||'symbol';
  const limit=Math.min(100,Math.max(1,parseInt(u.searchParams.get('limit'))||50)),offset=Math.max(0,parseInt(u.searchParams.get('offset'))||0),sql=where.join(' AND ');
  const [count,rows]=await env.DB.batch([env.DB.prepare('SELECT count(*) total FROM market_entities WHERE '+sql).bind(...args),env.DB.prepare('SELECT payload FROM market_entities WHERE '+sql+' ORDER BY '+sort+' LIMIT ? OFFSET ?').bind(...args,limit,offset)]);
  return marketJson({total:count.results[0].total,items:rows.results.map(r=>JSON.parse(r.payload))});
 }
 if(p.startsWith('/v1/market/stock/')&&request.method==='GET'){
  let symbol;try{symbol=decodeURIComponent(p.slice(17)).toUpperCase();}catch{return marketJson({error:'Invalid symbol'},400);}
  const r=await env.DB.prepare("SELECT payload FROM market_entities WHERE key=? AND kind IN ('detail','symbol') ORDER BY CASE kind WHEN 'detail' THEN 0 ELSE 1 END LIMIT 1").bind(symbol).first();return r?marketJson({status:'not_analyzed',...JSON.parse(r.payload)}):marketJson({error:'Symbol not found'},404);
 }
 if(p==='/v1/market/watchlist'){
  if(request.method==='POST'){
   if(!Array.isArray(body.symbols)||body.symbols.length>100||!body.symbols.every(marketSymbol))return marketJson({error:'Invalid watchlist'},422);
   body={symbols:[...new Set(body.symbols)]};await env.DB.prepare('INSERT INTO engine_state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,updated_ms=excluded.updated_ms').bind('market_watchlist',JSON.stringify(body),now).run();return marketJson(body);
  }
  const row=await marketState(env,'market_watchlist'),snapshot=await marketState(env,'market_snapshot');return marketJson(row?.value||{symbols:snapshot?.value?.watchlist||[]});
 }
 if(p==='/v1/market/jobs'&&request.method==='POST'){
  if(!['sync','scan','analyze','research'].includes(body.action)||(['analyze','research'].includes(body.action)&&!marketSymbol(body.symbol))||String(body.question||'').length>2000)return marketJson({error:'Invalid research request'},422);
  const state=await marketState(env,'market_snapshot');if(!state||now-state.updated>90000)return marketJson({error:'Research engine offline; saved evidence remains available'},503);
  const active=await env.DB.prepare("SELECT count(*) n FROM market_jobs WHERE status IN ('queued','running')").first();if(active.n>=20)return marketJson({error:'Research queue full; wait for an active task'},429);
  const id=crypto.randomUUID().replaceAll('-','').slice(0,16);body={action:body.action,symbol:body.symbol,scope:body.scope==='watchlist'?'watchlist':'all',question:body.question||'',language:body.language==='zh'?'zh':'en',deep:!!body.deep,external_id:id};
  const job={id,action:body.action,symbol:body.symbol,scope:body.scope,status:'queued',progress:0,message:'Waiting for research engine',created_at:now/1000};
  await env.DB.prepare('INSERT INTO market_jobs VALUES(?,?,?,?,?,?)').bind(id,'queued',JSON.stringify(body),JSON.stringify(job),now,now).run();return marketJson(job,202);
 }
 if(p==='/v1/market/jobs'&&request.method==='GET'){
  const rows=await env.DB.prepare('SELECT id,status,payload FROM market_jobs ORDER BY created_ms DESC LIMIT 50').all();const snapshot=await marketState(env,'market_snapshot');const map=new Map((snapshot?.value.jobs||[]).map(j=>[j.id,j]));for(const r of rows.results)map.set(r.id,marketJob(r));return marketJson({jobs:[...map.values()].sort((a,b)=>b.created_at-a.created_at).slice(0,50)});
 }
 const match=p.match(/^\/v1\/market\/jobs\/([a-f0-9]{16})(\/cancel)?$/);
 if(match){
  let row=await env.DB.prepare('SELECT id,status,payload FROM market_jobs WHERE id=?').bind(match[1]).first();
  if(match[2]&&request.method==='POST'){
   if(!row){const snap=await marketState(env,'market_snapshot'),j=snap?.value.jobs.find(j=>j.id===match[1]);if(j){await env.DB.prepare('INSERT INTO market_jobs VALUES(?,?,?,?,?,?)').bind(j.id,'cancelled',JSON.stringify({action:j.action,external_id:j.id}),JSON.stringify({...j,status:'cancelled'}),now,now).run();row={id:j.id,status:'cancelled',payload:JSON.stringify(j)};}}
   if(row){await env.DB.prepare("UPDATE market_jobs SET status='cancelled',updated_ms=? WHERE id=? AND status IN ('queued','running')").bind(now,match[1]).run();row=await env.DB.prepare('SELECT id,status,payload FROM market_jobs WHERE id=?').bind(match[1]).first();}
  }
  if(row)return marketJson(marketJob(row));
  const snap=await marketState(env,'market_snapshot'),j=snap?.value.jobs.find(j=>j.id===match[1]);return j?marketJson(j):marketJson({error:'Task not found'},404);
 }
 return marketJson({error:'Not found'},404);
}
const marketTools=[
 {name:'screen_us_stocks',description:'Search the current US stock directory and saved calculated forecasts. Missing forecasts are not predictions.',inputSchema:{type:'object',properties:{q:{type:'string'},kind:{type:'string',enum:['stock','etf','all']},sort:{type:'string',enum:['symbol','forecast','market_cap']}},additionalProperties:false}},
 {name:'read_stock_evidence',description:'Read dated quotes, real numerical forecasts, fundamentals, news, risks and available research for a symbol.',inputSchema:{type:'object',properties:{symbol:{type:'string'}},required:['symbol'],additionalProperties:false}},
 {name:'request_stock_research',description:'Queue grounded Qwen specialist research for a US stock. No orders or transactions.',inputSchema:{type:'object',properties:{symbol:{type:'string'},question:{type:'string'},language:{type:'string',enum:['zh','en']}},required:['symbol'],additionalProperties:false}},
 {name:'read_research_job',description:'Read progress of a queued stock analysis.',inputSchema:{type:'object',properties:{id:{type:'string'}},required:['id'],additionalProperties:false}},
 {name:'market_coverage',description:'Read actual current stock and forecast coverage, source entitlements and service health.',inputSchema:{type:'object',properties:{},additionalProperties:false}}
];
async function handleMarketMcp(request,env){
 if(new URL(request.url).pathname!=='/mcp')return null;if(request.method!=='POST')return marketJson({error:'POST required'},405);
 if(request.headers.get('Origin')&&request.headers.get('Origin')!==new URL(request.url).origin)return marketJson({error:'Origin not allowed'},403);
 const raw=await request.text();if(raw.length>32768)return marketJson({error:'Too large'},413);let rpc;try{rpc=JSON.parse(raw);}catch{return marketJson({error:'Invalid JSON'},400);}
 const reply=result=>marketJson({jsonrpc:'2.0',id:rpc.id,result});
 if(rpc.method==='server/discover')return reply({supportedVersions:['2026-07-28'],capabilities:{tools:{}}});
 if(rpc.method==='initialize')return reply({protocolVersion:rpc.params?.protocolVersion||'2026-07-28',capabilities:{tools:{}},serverInfo:{name:'FinOPD Market Research',version:'0.4.0'}});
 if(rpc.method==='notifications/initialized')return new Response(null,{status:202});
 if(rpc.method==='tools/list')return reply({tools:marketTools});
 if(rpc.method==='tools/call'){
  const name=rpc.params?.name,a=rpc.params?.arguments||{};let path,body;
  if(name==='screen_us_stocks')path='/v1/market/universe?'+new URLSearchParams({q:a.q||'',kind:a.kind||'stock',sort:a.sort||'symbol',limit:'20'});
  if(name==='read_stock_evidence')path='/v1/market/stock/'+encodeURIComponent(a.symbol||'');
  if(name==='market_coverage')path='/v1/market/status';
  if(name==='read_research_job')path='/v1/market/jobs/'+encodeURIComponent(a.id||'');
  if(name==='request_stock_research'){path='/v1/market/jobs';body={action:'research',symbol:a.symbol,question:a.question||'',language:a.language||'en'};}
  if(!path)return reply({content:[{type:'text',text:'Unknown tool'}],isError:true});
  const result=await handleMarket(new Request(new URL(path,request.url),body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:undefined),env);
  return reply({content:[{type:'text',text:await result.text()}],isError:!result.ok});
 }
 return marketJson({jsonrpc:'2.0',id:rpc.id,error:{code:-32601,message:'Method not found'}});
}
