"""Background calculations with explicit progress, durable results and real data only."""
import concurrent.futures,datetime as dt,hashlib,json,os,threading,time,uuid
from pathlib import Path
from typing import Literal
import pandas as pd
from fastapi import HTTPException
from pydantic import BaseModel,Field,field_validator,model_validator
from ..market import last_completed_session,US_UNIVERSE
from ..data import CutoffGuard
from ..data.providers import YFinanceProvider
from ..pipeline.factors import load_manifest
from .engine import analyze,Parameters,ENGINE_VERSION

class CalculationRequest(BaseModel):
    symbols:list[str]=Field(default_factory=lambda:list(US_UNIVERSE),min_length=2,max_length=20)
    capital:float=Field(default=100000,ge=1000,le=1e10)
    target_vol:float=Field(default=.12,ge=.02,le=.60)
    max_weight:float=Field(default=.30,gt=0,le=1)
    risk_aversion:float=Field(default=6,ge=.1,le=100)
    cost_bps:float=Field(default=12.5,ge=0,le=100)
    simulations:int=Field(default=4096,ge=512,le=16384)
    previous_weights:dict[str,float]=Field(default_factory=dict)
    seed:int=42
    forecast_pooling:Literal['individual','pooled']|None=None
    @field_validator('symbols')
    @classmethod
    def check_symbols(cls,v):
        import re
        v=list(dict.fromkeys(s.strip().upper() for s in v))
        if len(v)<2 or any(not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,9}',s) for s in v):raise ValueError('Use 2–20 valid US stock symbols')
        return v
    @model_validator(mode='after')
    def check_positions(self):
        import math
        if any(s not in self.symbols or not math.isfinite(v) or v<0 or v>1 for s,v in self.previous_weights.items()) or sum(self.previous_weights.values())>1.000001:raise ValueError('Current positions must be long-only and total at most 100%')
        return self

class QuantService:
    def __init__(self):
        self.root=Path(os.environ.get('FINOPD_STATE_DIR','runtime'));self.root.mkdir(parents=True,exist_ok=True)
        self.cache=self.root/'market';self.cache.mkdir(exist_ok=True);self.results=self.root/'calculations';self.results.mkdir(exist_ok=True)
        self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1);self.jobs={};self.lock=threading.Lock();self.feed=YFinanceProvider(True)
        path=os.environ.get('FINOPD_FACTOR_MANIFEST');self.private=load_manifest(Path(path)) if path else None
        profile_path=Path(__file__).resolve().parents[2]/'experiments'/'selected_profile.json'
        self.profile=json.loads(profile_path.read_text()) if profile_path.exists() else {}
    def submit(self,request):
        with self.lock:
            if any(j['status'] in ('queued','running') for j in self.jobs.values()):raise HTTPException(409,'A calculation is running. Wait for it to complete.')
            key=uuid.uuid4().hex[:16];self.jobs[key]={'id':key,'status':'queued','stage':'queued','progress':0.,'message':'Queued','created_at':dt.datetime.now(dt.timezone.utc).isoformat()}
            if len(self.jobs)>30:
                for old in list(self.jobs)[:-20]:self.jobs.pop(old,None)
        self.pool.submit(self.run,key,request);return self.jobs[key].copy()
    def run(self,key,req):
        j=self.jobs[key];j['status']='running';session=last_completed_session();frames={}
        def progress(stage,p,message):j.update(stage=stage,progress=round(.15+.85*p,3),message=message)
        try:
            for i,s in enumerate(req.symbols):
                j.update(stage='market_data',progress=.15*i/len(req.symbols),message=s)
                file=self.cache/f'{s}.csv';f=None
                if file.exists():
                    loaded=pd.read_csv(file,parse_dates=['date']).set_index('date')
                    if len(loaded) and loaded.index[-1].date()==session:f=loaded
                if f is None:
                    raw,_=self.feed.load(s,session);f=CutoffGuard(dt.datetime.now(dt.timezone.utc).date()).apply(raw,session,750).df
                    if f.index[-1].date()!=session:raise ValueError(f'{s}: latest completed market session missing')
                    f.to_csv(file,index_label='date')
                frames[s]=f
            params=Parameters(**{k:v for k,v in req.model_dump().items() if k not in ('symbols','previous_weights')})
            if params.forecast_pooling is None:
                verified_bank=self.private is not None and self.private.sha256==self.profile.get('factor_hash')
                params.forecast_pooling=self.profile.get('private_pooling','individual') if verified_bank else self.profile.get('public_pooling','individual')
            result=analyze(frames,params,req.previous_weights,session,progress,self.private)
            endpoint=os.environ.get('FINOPD_POLICY_URL','')
            if endpoint:
                import httpx
                j.update(stage='policy',progress=.97,message='Scoring learned allocation policy')
                try:
                    response=httpx.post(endpoint.rstrip('/')+'/v1/policy/score',json={'features':[{k:round(v,5) for k,v in s['policy_features'].items()} for s in result['securities']]},timeout=90,trust_env=False)
                    response.raise_for_status();scores=response.json()['scores']
                    if len(scores)!=len(result['securities']):raise ValueError('Policy response count mismatch')
                    for security,score in zip(result['securities'],scores):security['policy']=score
                    result['provenance']['policy_model_scored']=True
                    result['provenance']['policy_adapter_sha256']=scores[0]['adapter_sha256']
                    result['calculation_id']=hashlib.sha256((result['calculation_id']+scores[0]['adapter_sha256']).encode()).hexdigest()[:20]
                except (httpx.HTTPError,KeyError,ValueError) as exc:
                    result['provenance']['policy_model_scored']=False
                    result['provenance']['policy_status']='unavailable'
                    result['provenance']['policy_error']=type(exc).__name__
            result['created_at']=dt.datetime.now(dt.timezone.utc).isoformat();result['source']='Yahoo Finance adjusted daily OHLCV';result['source_cached_session']=str(session)
            serialized=json.dumps(result,allow_nan=False)
            for path in [self.results/(result['calculation_id']+'.json'),self.root/'quant_latest.json']:
                temporary=path.with_suffix('.tmp');temporary.write_text(serialized);temporary.replace(path)
            j.update(status='complete',result=result,progress=1.,stage='complete')
        except Exception as exc:j.update(status='failed',error=str(exc),stage='failed')
    def latest(self):
        path=self.root/'quant_latest.json';return json.loads(path.read_text()) if path.exists() else None

def register_quant(app):
    service=QuantService();app.state.quant=service
    @app.get('/v1/quant/status')
    def status():return {'engine_version':ENGINE_VERSION,'session':str(last_completed_session()),'universe':US_UNIVERSE,'latest':service.latest(),'running':[dict(j) for j in service.jobs.values() if j['status'] in ('queued','running')],'markets':['US'],'factor_provider':'private' if service.private else 'basic'}
    @app.post('/v1/quant/calculate',status_code=202)
    def calculate(req:CalculationRequest):return service.submit(req)
    @app.get('/v1/quant/jobs/{job_id}')
    def job(job_id:str):
        if job_id not in service.jobs:raise HTTPException(404,'Calculation not found')
        return service.jobs[job_id]
    @app.get('/v1/quant/experiments')
    def experiments():
        file=Path(__file__).resolve().parents[2]/'experiments'/'registry.json'
        return json.loads(file.read_text()) if file.exists() else {'experiments':[]}
