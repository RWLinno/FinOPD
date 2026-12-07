import re
from typing import Literal
from fastapi import HTTPException,Query
from pydantic import BaseModel,Field,field_validator,model_validator
from .service import MarketService,EXCHANGES
class JobRequest(BaseModel):
    action:Literal['sync','analyze','research','scan']
    symbol:str|None=None
    scope:Literal['all','watchlist']='all'
    question:str=Field(default='',max_length=2000)
    language:Literal['zh','en']='en'
    deep:bool=False
    external_id:str|None=Field(default=None,pattern='^[a-f0-9]{16}$')
    @field_validator('symbol')
    @classmethod
    def symbol_valid(cls,s):
        if s is not None:
            s=s.strip().upper()
            if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-^/$]{0,24}',s):raise ValueError('Invalid symbol')
        return s
    @model_validator(mode='after')
    def required(self):
        if self.action in ('analyze','research') and not self.symbol:raise ValueError('Symbol required')
        return self
class Watchlist(BaseModel):
    symbols:list[str]=Field(max_length=100)
    @field_validator('symbols')
    @classmethod
    def valid(cls,items):return list(dict.fromkeys(JobRequest.symbol_valid(x) for x in items))
def register_market(app):
    svc=MarketService();app.state.market=svc
    app.router.add_event_handler('startup',svc.start);app.router.add_event_handler('shutdown',svc.stop.set)
    @app.get('/v1/market/status')
    def status():
        s=svc.status();s['jobs']=[svc.public_job(j) for j in s['jobs']];return s
    @app.get('/v1/market/universe')
    def universe(q:str=Query(default='',max_length=100),kind:Literal['stock','etf','all']='stock',exchange:str='',sort:Literal['symbol','forecast','market_cap']='symbol',limit:int=Query(default=50,ge=1,le=100),offset:int=Query(default=0,ge=0)):
        return svc.store.directory(q,kind,EXCHANGES.get(exchange,exchange),sort,limit,offset)
    @app.get('/v1/market/stock/{symbol:path}')
    def stock(symbol:str):
        s=svc.store.detail(symbol.upper())
        if s is None:raise HTTPException(404,'Symbol not found')
        return {**s,'status':s.get('status','not_analyzed')}
    @app.get('/v1/market/jobs')
    def jobs():return {'jobs':[svc.public_job(j) for j in svc.store.jobs()]}
    @app.post('/v1/market/jobs',status_code=202)
    def submit(req:JobRequest):
        try:return svc.public_job(svc.submit(req.model_dump()))
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
    @app.get('/v1/market/jobs/{key}')
    def job(key:str):
        j=svc.store.job(key)
        if not j:raise HTTPException(404,'Job not found')
        return svc.public_job(j)
    @app.post('/v1/market/jobs/{key}/cancel')
    def cancel(key:str):
        j=svc.store.job(key)
        if not j:raise HTTPException(404,'Job not found')
        if j['request'].get('scope')=='all' and j['action']=='scan':svc.store.set('all_scan_enabled',False)
        if j['status'] in ('queued','running'):j=svc.store.update_job(key,status='cancelled',message='Cancelled by user')
        return svc.public_job(j)
    @app.get('/v1/market/watchlist')
    def watchlist():return {'symbols':svc.watchlist()}
    @app.post('/v1/market/watchlist')
    def save_watchlist(req:Watchlist):
        if any(not svc.store.symbol(s) for s in req.symbols):raise HTTPException(422,'Watchlist contains an unknown US security')
        svc.store.set('watchlist',req.symbols);return {'symbols':req.symbols}
