"""Durable all-market research queue. A directory entry is never a prediction."""
import datetime as dt,json,os,threading,time
from pathlib import Path
import exchange_calendars as xcals
import pandas as pd
from .store import Store,encoded
from .providers import Finnhub,History,DataUnavailable,RateLimited,stamp,finite_json,nasdaq_directory
from .analytics import numerical,headline_statistics
from .research import run_research
from ..market import last_completed_session

DEFAULT_WATCHLIST=['SPY','QQQ','AAPL','MSFT','AMZN','GOOGL','META','TSLA','NVDA','JPM','JNJ','WMT']
EXCHANGES={'NASDAQ':'XNAS','NYSE':'XNYS','AMEX':'XASE','ARCA':'ARCX','CBOE':'BATS','OTC':'OOTC'}
class MarketService:
    def __init__(self,root=None):
        self.root=Path(root or os.environ.get('FINOPD_STATE_DIR','runtime'));self.root.mkdir(parents=True,exist_ok=True)
        self.store=Store(self.root/'market_hub.sqlite3');self.feed=Finnhub(self.store);self.history=History(self.root/'history',self.feed,self.store)
        self.stop=threading.Event();self.threads=[];self.private=None
        manifest=os.environ.get('FINOPD_FACTOR_MANIFEST')
        if manifest:
            from ..pipeline.factors import load_manifest
            self.private=load_manifest(Path(manifest))
    def start(self):
        self.store.recover()
        for research in (False,True):
            t=threading.Thread(target=self.worker,args=(research,),daemon=True,name='market-research' if research else 'market-data');t.start();self.threads.append(t)
        t=threading.Thread(target=self.schedule,daemon=True,name='market-schedule');t.start();self.threads.append(t)
    def watchlist(self):return self.store.get('watchlist',DEFAULT_WATCHLIST)
    def status(self):
        session=str(last_completed_session());c=self.store.coverage(session);directory=self.store.get('directory',{})
        with self.store.db() as db:
            memory=db.execute('SELECT count(*) total,sum(actual IS NOT NULL) matured FROM forecasts').fetchone()
        return {'session':session,'engine_version':'0.4.0','universe':{**{k:c[k] for k in ['total','equities','etfs']},**directory},'coverage':{**{k:c[k] for k in ['predicted','stale','failed']},'pending':max(0,c['total']-c['predicted']-c['stale']-c['failed'])},'providers':[self.feed.capabilities(),{'id':'yahoo','configured':os.environ.get('FINOPD_ENABLE_YFINANCE','1')=='1','capabilities':{'history':True},'role':'Supplementary adjusted historical prices; not a licensed live feed'}],'jobs':self.store.jobs(),'watchlist':self.watchlist(),'memory':{'recorded':int(memory['total'] or 0),'matured':int(memory['matured'] or 0),'protocol':'next-close entry, five sessions holding; outcomes recorded only after maturity'},'research_model':{'configured':bool(os.environ.get('FINOPD_RESEARCH_MODEL_URL') or os.environ.get('FINOPD_POLICY_URL')),'id':os.environ.get('FINOPD_RESEARCH_MODEL','Qwen3.5-9B'),'skills':['equity','news','quant','market','risk']},'updated_at':stamp()}
    def submit(self,request):
        if request['action'] in ('analyze','research') and not self.store.symbol(request['symbol']):raise ValueError('Symbol is absent from the current US directory; synchronize the directory first')
        if request['action']=='scan':
            if request.get('scope')=='all':
                self.store.set('all_scan_enabled',True);self.store.set('all_scan_requested_session',str(last_completed_session()))
            for j in self.store.jobs():
                if j['action']=='scan' and j['status'] in ('queued','running') and j['request'].get('scope')==request.get('scope'):
                    if request.get('external_id') and request['external_id']!=j['id']:
                        alias=self.store.create_job(request);return self.store.update_job(alias['id'],status='complete',progress=1,linked_job=j['id'],message='An equivalent scan is already active')
                    return j
        return self.store.create_job(request)
    def sync(self):
        try:rows,as_of,source=self.feed.directory()
        except RateLimited:raise
        except DataUnavailable:rows,as_of,source=nasdaq_directory()
        self.store.put_symbols(rows);self.store.set('directory',{'as_of':as_of,'source':source,'securities_in_provider_snapshot':len(rows)})
        return len(rows)
    def remember(self,symbol,frame,forecast):
        calendar=xcals.get_calendar('XNYS');session=pd.Timestamp(forecast['session']);maturity=str(calendar.session_offset(session,6).date());payload=encoded(forecast)
        with self.store.db() as c:
            c.execute('INSERT OR IGNORE INTO forecasts(symbol,session,model,maturity,expected,payload) VALUES(?,?,?,?,?,?)',(symbol,str(session.date()),forecast['model'],maturity,forecast['expected_return'],payload))
            rows=c.execute('SELECT session,model,maturity FROM forecasts WHERE symbol=? AND actual IS NULL AND maturity<=?',(symbol,str(frame.index[-1].date()))).fetchall()
            for row in rows:
                entry=calendar.session_offset(pd.Timestamp(row['session']),1);end=pd.Timestamp(row['maturity'])
                if entry in frame.index and end in frame.index:
                    a=float(frame.loc[entry,'close']);b=float(frame.loc[end,'close']);c.execute('UPDATE forecasts SET entry=?,exit=?,actual=? WHERE symbol=? AND session=? AND model=?',(a,b,b/a-1,symbol,row['session'],row['model']))
    def analyze(self,symbol,deep=True,progress=None):
        progress=progress or (lambda *a:None);row=self.store.symbol(symbol)
        if not row:raise DataUnavailable('Unknown US security')
        old=self.store.detail(symbol) or {};detail={**old,**row,'symbol':symbol,'reference_session':str(last_completed_session()),'evidence':list(old.get('evidence',[])),'coverage':dict(old.get('coverage',{}))};session=last_completed_session()
        def evidence(key,source,kind,when,url):
            detail['evidence']=[x for x in detail['evidence'] if x['id']!=key]+[{'id':key,'source':source,'kind':kind,'as_of':when,'url':url}]
        if deep:
            today=dt.datetime.now(dt.timezone.utc).date()
            endpoints=[('quote','/quote',{'symbol':symbol},60,'Q1'),('profile','/stock/profile2',{'symbol':symbol},86400,'P1'),('fundamentals','/stock/metric',{'symbol':symbol,'metric':'all'},21600,'F1'),('news','/company-news',{'symbol':symbol,'from':str(today-dt.timedelta(days=7)),'to':str(today)},1800,'N1'),('earnings','/stock/earnings',{'symbol':symbol,'limit':8},21600,'E1'),('recommendations','/stock/recommendation',{'symbol':symbol},21600,'A1'),('insiders','/stock/insider-transactions',{'symbol':symbol,'from':str(today-dt.timedelta(days=90)),'to':str(today)},21600,'I1')]
            for i,(key,path,params,ttl,eid) in enumerate(endpoints):
                progress(.05+.45*i/len(endpoints),'Loading '+key)
                try:
                    result=self.feed.get(path,params,ttl);d=result['data'];detail['coverage'][key]={'status':'available','source':result['source'],'fetched_at':result['fetched_at']}
                    if key=='quote':
                        if not d.get('c') or not d.get('t'):raise DataUnavailable('Provider returned no current quote')
                        detail[key]={'price':d['c'],'change_pct':d.get('dp'),'change':d.get('d'),'previous_close':d.get('pc'),'open':d.get('o'),'high':d.get('h'),'low':d.get('l'),'as_of':dt.datetime.fromtimestamp(d['t'],dt.timezone.utc).isoformat(),'source':'Finnhub','session_delay':'Provider timestamp shown; exchange entitlement determines delay'}
                    elif key=='profile':detail[key]=d;detail.update(sector=d.get('finnhubIndustry'),market_cap=d.get('marketCapitalization'),market_cap_unit='USD million')
                    elif key=='fundamentals':detail[key]=d.get('metric',{});detail['fundamental_units']={'marketCapitalization':'USD million','growth_and_margin':'percentage points'}
                    elif key=='news':detail[key]=[{k:r.get(k) for k in ['id','headline','source','url','datetime','summary']} for r in d[:20]]
                    elif key=='insiders':detail[key]=d.get('data',[])[:30]
                    else:detail[key]=d[:8] if isinstance(d,list) else d
                    evidence(eid,'Finnhub',key,detail['quote']['as_of'] if key=='quote' else result['fetched_at'],'https://finnhub.io/docs/api'+path)
                except RateLimited:raise
                except DataUnavailable as exc:detail['coverage'][key]={'status':'unavailable','reason':str(exc)}
            detail['headline_statistics']=headline_statistics(detail.get('news',[]))
        progress(.60,'Fitting causal forecast')
        try:
            frame,meta=self.history.load(symbol,session);result=numerical(frame,self.private);detail.update(result)
            detail['coverage']['history']={'status':'stale' if meta.get('stale') else 'available',**meta}
            evidence('T1',meta.get('source','Historical market data'),'adjusted_daily_prices',meta.get('as_of',str(session)),'https://finance.yahoo.com/quote/'+symbol+'/history/' if meta.get('source')=='Yahoo Finance' else 'https://finnhub.io/docs/api/stock-candles')
            if not detail.get('quote'):
                close_time=xcals.get_calendar('XNYS').session_close(pd.Timestamp(result['forecast']['session'])).isoformat()
                detail['quote']={'price':float(frame.close.iloc[-1]),'change_pct':float((frame.close.iloc[-1]/frame.close.iloc[-2]-1)*100),'as_of':close_time,'source':meta.get('source','History')+' adjusted daily close','price_type':'adjusted_close','live':False}
            evidence('M1','FinOPD numerical engine','forecast_validation_and_risk',result['forecast']['session'],'/v1/market/stock/'+symbol)
            detail['status']='stale' if result['forecast']['session']!=str(session) else 'ready';self.remember(symbol,frame,result['forecast'])
        except RateLimited:raise
        except (DataUnavailable,ValueError) as exc:
            detail['coverage']['history']={'status':'unavailable','reason':str(exc)[:200]};detail['status']='failed' if not detail.get('forecast') else 'stale'
        detail['market_context']=[]
        for benchmark in ['SPY','QQQ']:
            reference=self.store.detail(benchmark) or {}
            if reference.get('technicals'):
                detail['market_context'].append({'symbol':benchmark,'quote':reference.get('quote'),'technicals':reference['technicals'],'forecast':reference.get('forecast'),'session':reference.get('forecast',{}).get('session')})
        if detail['market_context']:evidence('B1','Cached benchmark calculations','broad_market_and_growth_benchmarks',str(session),'/v1/market/stock/SPY')
        context_path=Path(os.environ.get('FINOPD_PUBLIC_CONTEXT','pages/data/context.json'))
        if context_path.is_file():
            try:
                context=json.loads(context_path.read_text())
                detail['macro_context']=[{k:r[k] for k in ['id','name','unit','value','date','source','url'] if k in r} for r in context.get('macro',[])]
                detail['filings']=[r for r in context.get('filings',[]) if r.get('symbol')==symbol][:5]
                if detail['macro_context']:evidence('G1','FRED','dated_macro_observations',context.get('generated_at',''),'https://fred.stlouisfed.org/')
                if detail['filings']:evidence('S1','SEC EDGAR','filing_metadata',context.get('generated_at',''),'https://www.sec.gov/edgar/search/')
            except (OSError,ValueError,TypeError):pass
        latest=self.store.detail(symbol) or {}
        if latest.get('research'):detail['research']=latest['research']
        detail['updated_at']=stamp();detail=finite_json(detail);self.store.put_detail(symbol,detail)
        self.store.put_symbols([{k:detail[k] for k in ['symbol','name','exchange','kind','sector','market_cap','market_cap_unit','status','quote','forecast','updated_at'] if k in detail}]);return detail
    def process(self,job):
        key=job['id'];req=job['request'];action=req['action']
        def progress(p,message):
            if self.store.job(key)['status']=='cancelled':raise InterruptedError('Cancelled')
            self.store.update_job(key,progress=p,message=message)
        if action=='sync':n=self.sync();self.store.update_job(key,status='complete',progress=1,message=f'{n} directory entries synchronized');return
        if action=='scan':
            symbols=job.get('symbols')
            if symbols is None:
                symbols=self.watchlist() if req.get('scope')=='watchlist' else self.store.all_symbols()
                if not symbols:raise DataUnavailable('No stock directory available')
                self.store.update_job(key,symbols=symbols,scan_started_session=str(last_completed_session()))
            cursor=job.get('cursor',0);success=job.get('succeeded',0);failures=job.get('failed',0)
            if cursor<len(symbols):
                symbol=symbols[cursor];progress(cursor/len(symbols),f'{symbol} · {cursor}/{len(symbols)}')
                detail=self.analyze(symbol,deep=req.get('scope')=='watchlist');success+=int(detail['status']=='ready');failures+=int(detail['status']!='ready');cursor+=1
            complete=cursor>=len(symbols)
            self.store.update_job(key,status='complete' if complete else 'queued',progress=cursor/len(symbols),cursor=cursor,total=len(symbols),succeeded=success,failed=failures,symbols=symbols,message=f'{cursor}/{len(symbols)} processed · {success} current forecasts',retry_at=0);return
        if action=='analyze':
            detail=self.analyze(req['symbol'],deep=True,progress=progress)
            self.store.update_job(key,status='complete',progress=1,symbol=req['symbol'],message='Research data refreshed',result_status=detail['status']);return
        if action=='research':
            detail=self.analyze(req['symbol'],deep=True,progress=progress)
            report=run_research(detail,req.get('question') or 'Assess the evidence, risks and decision conditions for this stock.',req.get('language','en'),progress)
            detail['research']=report;detail['updated_at']=stamp();self.store.put_detail(req['symbol'],detail)
            self.store.update_job(key,status='complete' if report['status'] in ('complete','partial') else 'failed',progress=1,symbol=req['symbol'],message='Research report '+report['status']);return
    def worker(self,research):
        while not self.stop.is_set():
            job=self.store.claim(research)
            if not job:self.stop.wait(1);continue
            try:self.process(job)
            except InterruptedError:pass
            except RateLimited as exc:self.store.update_job(job['id'],status='queued',retry_at=time.time()+300,message=str(exc))
            except Exception as exc:self.store.update_job(job['id'],status='failed',message=type(exc).__name__+': '+str(exc)[:180])
    def schedule(self):
        while not self.stop.is_set():
            try:
                day=str(dt.datetime.now(dt.timezone.utc).date());session=str(last_completed_session())
                if self.store.get('directory_day')!=day:
                    self.submit({'action':'sync'});self.store.set('directory_day',day)
                if self.store.get('watchlist_session')!=session and self.store.coverage(session)['total']:
                    self.submit({'action':'scan','scope':'watchlist'});self.store.set('watchlist_session',session)
                if self.store.get('all_scan_enabled') and self.store.get('all_scan_requested_session')!=session:
                    active=any(j['action']=='scan' and j['status'] in ('queued','running') and j['request'].get('scope')=='all' for j in self.store.jobs())
                    if not active:self.submit({'action':'scan','scope':'all'})
            except Exception:pass
            self.stop.wait(60)
    @staticmethod
    def public_job(job):return {**{k:v for k,v in job.items() if k not in {'symbols','request'}},'symbol':job.get('symbol') or job.get('request',{}).get('symbol'),'scope':job.get('request',{}).get('scope')}
