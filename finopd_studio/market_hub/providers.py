"""Credential-safe, cached and rate-limited live market data adapters."""
import csv,datetime as dt,hashlib,io,json,os,re,threading,time
from pathlib import Path
from urllib.parse import urlparse
import httpx
import pandas as pd

class DataUnavailable(RuntimeError):pass
class RateLimited(DataUnavailable):pass

class Pace:
    def __init__(self,rpm):self.interval=60/max(1,rpm);self.next=0.;self.lock=threading.Lock()
    def wait(self):
        with self.lock:
            delay=max(0,self.next-time.monotonic());self.next=max(self.next,time.monotonic())+self.interval
        if delay:time.sleep(delay)
    def defer(self,seconds):
        with self.lock:self.next=max(self.next,time.monotonic()+seconds)

def stamp():return dt.datetime.now(dt.timezone.utc).isoformat()
def finite_json(value):
    if isinstance(value,dict):return {k:finite_json(v) for k,v in value.items()}
    if isinstance(value,list):return [finite_json(v) for v in value]
    if isinstance(value,float) and not __import__('math').isfinite(value):return None
    return value

class Finnhub:
    def __init__(self,store):
        self.store=store;self.key=os.environ.get('FINNHUB_API_KEY','')
        path=os.environ.get('FINOPD_MARKET_CREDENTIALS')
        if not self.key and path:self.key=json.loads(Path(path).read_text()).get('finnhub_api_key','')
        self.pace=Pace(float(os.environ.get('FINNHUB_REQUESTS_PER_MINUTE','45')))
        self.client=httpx.Client(timeout=45,trust_env=os.environ.get('FINOPD_DATA_TRUST_ENV','0')=='1')
        self.identity=hashlib.sha256(self.key.encode()).hexdigest()[:12]
    def get(self,path,params=None,ttl=3600,refresh=False):
        if not self.key:raise DataUnavailable('Finnhub credential is not configured')
        params=params or {};key='fh:'+self.identity+':'+path+':'+json.dumps(params,sort_keys=True)
        if not refresh:
            cached=self.store.cached(key)
            if cached is not None:return {**cached,'cached':True}
        blocked=self.store.cached('denied:'+key.split(':',3)[0]+':'+self.identity+':'+path)
        if blocked:raise DataUnavailable(path+': Finnhub entitlement required')
        self.pace.wait();started=time.monotonic()
        try:
            response=self.client.get('https://finnhub.io/api/v1'+path,params=params,headers={'X-Finnhub-Token':self.key})
            if response.is_redirect:
                destination=response.headers.get('location','');parsed=urlparse(destination)
                if parsed.scheme!='https' or parsed.hostname not in {'static.finnhub.io','static2.finnhub.io','finnhub.io'}:raise DataUnavailable('Unrecognized Finnhub download destination')
                # Never forward the custom API credential to a download origin.
                response=self.client.get(destination,headers={})
            if response.status_code==429:
                self.pace.defer(65);raise RateLimited('Finnhub quota reached; request deferred')
            if response.status_code==403:
                self.store.cache('denied:fh:'+self.identity+':'+path,True,86400);raise DataUnavailable(path+': Finnhub entitlement required')
            if response.status_code!=200:raise DataUnavailable(path+': provider HTTP '+str(response.status_code))
            data=response.json()
            if isinstance(data,dict) and data.get('error'):raise DataUnavailable(path+': provider rejected request')
        except (httpx.HTTPError,ValueError) as exc:raise DataUnavailable(path+': '+type(exc).__name__) from None
        result={'data':finite_json(data),'source':'Finnhub','endpoint':path,'fetched_at':stamp(),'latency_ms':round((time.monotonic()-started)*1000),'cached':False}
        self.store.cache(key,result,ttl);return result
    def capabilities(self):
        return {'id':'finnhub','configured':bool(self.key),'capabilities':{'quotes':bool(self.key),'fundamentals':bool(self.key),'news':bool(self.key),'earnings':bool(self.key),'recommendations':bool(self.key),'history':bool(self.key) and not bool(self.store.cached('denied:fh:'+self.identity+':/stock/candle'))},'history_entitlement':'not entitled' if self.store.cached('denied:fh:'+self.identity+':/stock/candle') else 'not yet verified'}
    def directory(self):
        result=self.get('/stock/symbol',{'exchange':'US'},ttl=86400)
        if not isinstance(result['data'],list):raise DataUnavailable('Invalid security directory')
        rows=[]
        for row in result['data']:
            s=row.get('symbol','').upper()
            if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-^/$]{0,24}',s):continue
            kind='stock' if row.get('type') in {'Common Stock','ADR','REIT','PUBLIC','GDR','NVDR'} else 'etf' if row.get('type')=='ETP' else 'other'
            rows.append({'symbol':s,'name':row.get('description',s),'exchange':row.get('mic',''),'kind':kind,'security_type':row.get('type',''),'currency':row.get('currency','USD'),'directory_source':'Finnhub','directory_as_of':result['fetched_at']})
        return rows,result['fetched_at'],'Finnhub US security directory'

class History:
    def __init__(self,root,finnhub,store):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.finnhub=finnhub;self.store=store
        self.pace=Pace(float(os.environ.get('FINOPD_HISTORY_REQUESTS_PER_MINUTE','45')));self.lock=threading.Lock()
    def load(self,symbol,session):
        with self.lock:return self._load(symbol,session)
    def _load(self,symbol,session):
        name=hashlib.sha256(symbol.encode()).hexdigest()[:24];file=self.root/(name+'.csv');meta=self.store.get('history:'+symbol,{})
        if file.exists():
            frame=pd.read_csv(file,index_col='date',parse_dates=True)
            if len(frame) and frame.index[-1].date()>=session:return frame.loc[:pd.Timestamp(session)],meta
        # Existing accepted snapshots can be reused without a fresh network request.
        old=self.root.parent/'market'/(symbol+'.csv') if re.fullmatch(r'[A-Z0-9.\-]+',symbol) else None
        if old and old.exists():
            frame=pd.read_csv(old,index_col='date',parse_dates=True)
            if len(frame) and frame.index[-1].date()==session:
                meta={'source':'Yahoo Finance','adjustment':'splits and dividends','as_of':str(session),'fetched_at':stamp(),'snapshot_reused':True};self.save(file,frame,symbol,meta);return frame,meta
        source=None;frame=None
        if self.finnhub.key and not self.store.cached('denied:fh:'+self.finnhub.identity+':/stock/candle'):
            try:
                end=dt.datetime.combine(session+dt.timedelta(days=1),dt.time(),dt.timezone.utc);start=end-dt.timedelta(days=1400)
                r=self.finnhub.get('/stock/candle',{'symbol':symbol,'resolution':'D','from':int(start.timestamp()),'to':int(end.timestamp())},ttl=21600)
                d=r['data']
                if d.get('s')=='ok' and len(d.get('t',[])):
                    frame=pd.DataFrame({k:d[v] for k,v in [('open','o'),('high','h'),('low','l'),('close','c'),('volume','v')]},index=pd.to_datetime(d['t'],unit='s',utc=True).tz_localize(None).normalize());source={'source':'Finnhub','adjustment':'splits','fetched_at':r['fetched_at']}
            except RateLimited:raise
            except DataUnavailable:pass
        if frame is None:
            if os.environ.get('FINOPD_ENABLE_YFINANCE','1')!='1':raise DataUnavailable('Historical candles unavailable under current entitlement')
            if self.store.cached('yahoo_cooldown'):raise RateLimited('Historical data provider is cooling down after rate limiting')
            self.pace.wait()
            try:
                import yfinance as yf
                # Class-share notation differs between the two vendors.
                ticker=symbol.replace('.','-')
                frame=yf.Ticker(ticker).history(start=str(session-dt.timedelta(days=1400)),end=str(session+dt.timedelta(days=1)),auto_adjust=True,actions=False,raise_errors=True)
                frame.columns=[str(c).lower() for c in frame.columns];frame.index=pd.DatetimeIndex(frame.index).tz_localize(None).normalize();frame=frame[['open','high','low','close','volume']]
                source={'source':'Yahoo Finance','adjustment':'splits and dividends','fetched_at':stamp()}
            except Exception as exc:
                if 'RateLimit' in type(exc).__name__:
                    self.store.cache('yahoo_cooldown',True,300);raise RateLimited('Historical data provider rate limited; scan will resume') from None
                raise DataUnavailable('Historical prices unavailable: '+type(exc).__name__) from None
        frame=frame[~frame.index.duplicated(keep='last')].sort_index().loc[:pd.Timestamp(session)].dropna();frame=frame[(frame['close']>0)&(frame['volume']>=0)]
        if len(frame)<30:raise DataUnavailable('Fewer than 30 valid observations; no forecast produced')
        source={**source,'as_of':str(frame.index[-1].date()),'requested_session':str(session),'stale':frame.index[-1].date()!=session,'observations':len(frame)}
        self.save(file,frame,symbol,source);return frame,source
    def save(self,file,frame,symbol,meta):
        temp=file.with_suffix('.tmp');frame.to_csv(temp,index_label='date');temp.replace(file);self.store.set('history:'+symbol,meta)

def nasdaq_directory():
    response=httpx.get('https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt',timeout=45,trust_env=False);response.raise_for_status();rows=[]
    exchanges={'Q':'XNAS','N':'XNYS','A':'XASE','P':'ARCX','Z':'BATS','V':'IEXG','T':'TXSE'}
    for item in csv.DictReader(io.StringIO(response.text),delimiter='|'):
        if item.get('Test Issue')!='N' or not item.get('Symbol'):continue
        name=item.get('Security Name','');kind='etf' if item.get('ETF')=='Y' else 'other' if re.search(r'\b(warrant|preferred|units?|notes?|rights|bonds?)\b',name,re.I) else 'stock'
        rows.append({'symbol':item['Symbol'],'name':name,'exchange':exchanges.get(item.get('Listing Exchange'),item.get('Listing Exchange','')),'kind':kind,'directory_source':'Nasdaq Trader','directory_as_of':stamp(),'currency':'USD'})
    return rows,stamp(),'Nasdaq Trader listed security directory (OTC not included)'
