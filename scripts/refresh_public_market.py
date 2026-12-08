"""Read the private desk from CI, publish only the reviewed numerical projection.

FINOPD_SITE_TOKEN is a repository secret, never a browser variable. This task
performs GET requests only and cannot trigger model jobs or broker operations.
"""
from __future__ import annotations
import argparse, concurrent.futures, datetime as dt, json, os, time, urllib.request
from pathlib import Path
from urllib.parse import quote
from export_public_workspace import CURATED, stock_projection, clean, pick

SITE='https://finopd-research-2027.meanderinghawthorn4.chatgpt.site'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request(path, token):
    for attempt in range(3):
        try:
            req=urllib.request.Request(SITE+path,headers={'OAI-Sites-Authorization':'Bearer '+token,'Accept':'application/json','User-Agent':'FinOPD-Workspace-Publisher/0.5'})
            with urllib.request.build_opener(NoRedirect).open(req,timeout=35) as response:return json.load(response)
        except Exception:
            if attempt==2:raise
            time.sleep(1+attempt)

def publication_listing(d):
    value=pick(d,['symbol','name','exchange','kind','sector','status','market_cap'])
    value['quote']=pick(d.get('quote',{}),['price','change_pct','as_of'])
    value['forecast']=pick(d.get('forecast',{}),['expected_return','low_return','high_return','session','model','quality','rank_ic'])
    return clean(value)

def refresh(out,token):
    dataset=json.loads((out/'workspace.json').read_text())
    status=request('/v1/market/status',token)
    first=request('/v1/market/publication/0',token)
    total=first['total'];rows=list(first['items'])
    if not 100<=total<=100000:raise ValueError('Unexpected directory size')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        pages=pool.map(lambda page:request(f'/v1/market/publication/{page}',token),range(1,(total+999)//1000))
        for page in pages:rows.extend(page['items'])
        stocks=list(pool.map(lambda symbol:stock_projection(request('/v1/market/stock/'+quote(symbol,safe=''),token)),CURATED))
    if len(rows)!=total or len({r['symbol'] for r in rows})!=total:raise ValueError('Directory changed during read; retry next refresh')
    dates={};models={};exchanges={}
    for row in rows:
        f=row.get('forecast',{});session=f.get('session')
        if session:
            dates[session]=dates.get(session,0)+1;model=f.get('model','unknown');models[model]=models.get(model,0)+1
        if row.get('kind')=='stock':
            ex=row.get('exchange','Other');exchanges[ex]=exchanges.get(ex,0)+1
    dataset['stocks']=stocks
    dataset['generated_at']=dt.datetime.now(dt.timezone.utc).isoformat()
    dataset['engine_heartbeat_at']=status.get('heartbeat_at')
    dataset['coverage']={'directory':total,'by_session':dates,'models':models,'exchanges':exchanges,
        'memory_records':status.get('memory',{}).get('recorded',0),'memory_matured':status.get('memory',{}).get('matured',0)}
    dataset.pop('breadth',None)  # Do not retain an older breadth aggregate.
    for filename,value in [('workspace.json',dataset),('universe.json',[publication_listing(r) for r in rows])]:
        path=out/filename;tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(clean(value),ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n');tmp.replace(path)
    return {'securities':total,'curated_stocks':len(stocks),'models':models,'generated_at':dataset['generated_at']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='pages/data');p.add_argument('--credentials');p.add_argument('--required',action='store_true');a=p.parse_args()
    token=os.environ.get('FINOPD_SITE_TOKEN','')
    if a.credentials:token=json.loads(Path(a.credentials).read_text())['site_token']
    if not token:print('Market snapshot retained: no unattended source credential configured.');return
    try:print(json.dumps(refresh(Path(a.output),token)))
    except Exception as exc:
        # Never log a request object or provider response; no headers enter logs.
        print(json.dumps({'status':'snapshot retained','reason':type(exc).__name__}))
        if a.required:raise SystemExit(1) from None

if __name__=='__main__':main()
