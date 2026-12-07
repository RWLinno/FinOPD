"""Regression checks for queue persistence, provider isolation and honest forecasts."""
import datetime as dt,json
import httpx,numpy as np,pandas as pd,pytest
from finopd_studio.market_hub.store import Store
from finopd_studio.market_hub.providers import Finnhub,DataUnavailable,RateLimited
from finopd_studio.market_hub.analytics import numerical
from finopd_studio.market_hub.api import JobRequest
from finopd_studio.market_hub.service import MarketService

def test_queue_resume_priority_and_cancel(tmp_path):
    s=Store(tmp_path/'x.sqlite');scan=s.create_job({'action':'scan'});a=s.create_job({'action':'analyze','symbol':'X'});r=s.create_job({'action':'research','symbol':'X'})
    assert s.claim()['id']==a['id'];assert s.claim(True)['id']==r['id']
    s.update_job(a['id'],status='cancelled');s.update_job(a['id'],status='complete');assert s.job(a['id'])['status']=='cancelled'
    s.update_job(scan['id'],retry_at=10**12);assert s.claim() is None
    s.recover();assert s.job(r['id'])['status']=='queued'
    assert s.create_job({'action':'research','external_id':r['id']})['id']==r['id']

def test_directory_filters_and_delta(tmp_path):
    s=Store(tmp_path/'x.sqlite');s.put_symbols([{'symbol':'AAPL','name':'Apple','kind':'stock','exchange':'XNAS'},{'symbol':'SPY','name':'ETF','kind':'etf','exchange':'ARCX'}]);s.put_symbols([{'symbol':'AAPL','forecast':{'session':'2026-12-04','expected_return':.01},'status':'ready'}])
    assert s.directory(q='app')['total']==1;assert s.directory(q='%')['total']==0
    assert s.directory(kind='etf')['total']==1;assert s.directory(kind='all')['total']==2
    assert s.coverage('2026-12-04')['predicted']==1;assert s.symbol('AAPL')['kind']=='stock'
    assert len(s.changes())==3;assert s.changes(2)[0]['key']=='AAPL'

def test_finnhub_redirect_never_forwards_key(tmp_path,monkeypatch):
    monkeypatch.setenv('FINNHUB_API_KEY','test-private-credential');f=Finnhub(Store(tmp_path/'x.sqlite'));seen=[]
    def transport(req):
        seen.append(req)
        if req.url.host=='finnhub.io':return httpx.Response(302,headers={'location':'https://static2.finnhub.io/directory?Authorization=signed'},request=req)
        return httpx.Response(200,json=[{'symbol':'AAPL'}],request=req)
    f.client=httpx.Client(transport=httpx.MockTransport(transport));result=f.get('/stock/symbol')
    assert seen[0].headers['X-Finnhub-Token']=='test-private-credential';assert 'X-Finnhub-Token' not in seen[1].headers
    assert 'credential' not in json.dumps(result);assert 'signed' not in json.dumps(result)

def test_entitlement_cached_and_rate_limit(tmp_path,monkeypatch):
    monkeypatch.setenv('FINNHUB_API_KEY','test');f=Finnhub(Store(tmp_path/'x.sqlite'));calls=[]
    def denied(req):calls.append(req);return httpx.Response(403,request=req)
    f.client=httpx.Client(transport=httpx.MockTransport(denied))
    for _ in range(2):
        with pytest.raises(DataUnavailable):f.get('/stock/candle')
    assert len(calls)==1;assert f.capabilities()['capabilities']['history'] is False
    f.pace.next=0;f.client=httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(429,request=r)))
    with pytest.raises(RateLimited):f.get('/quote')

def prices(n=90):
    rng=np.random.default_rng(7);p=100*np.exp(np.cumsum(rng.normal(.0001,.012,n)));return pd.DataFrame({'open':p,'high':p*1.01,'low':p*.99,'close':p,'volume':100000},index=pd.bdate_range('2025-01-01',periods=n))
def test_short_history_never_fabricates_validation():
    result=numerical(prices());f=result['forecast'];assert f['validation_observations']==0 and f['rank_ic'] is None
    assert f['quality']=='limited_history_prior';assert not result['risk']['evidence_gate'];assert len(result['history'])==90
    assert f['low_return']<f['expected_return']<f['high_return']

def test_input_rejects_paths_and_oversized_questions():
    for symbol in ['../../private','AAPL?token=x','<script>']:
        with pytest.raises(ValueError):JobRequest(action='analyze',symbol=symbol)
    with pytest.raises(ValueError):JobRequest(action='research')

def test_memory_matures_only_after_execution_window(tmp_path,monkeypatch):
    monkeypatch.delenv('FINOPD_FACTOR_MANIFEST',raising=False);svc=MarketService(tmp_path);f=prices();f.index=pd.bdate_range('2026-10-01',periods=len(f))
    forecast={'session':'2026-10-05','model':'test','expected_return':.01};early=f.loc[:'2026-10-07'];svc.remember('AAPL',early,forecast)
    with svc.store.db() as c:assert c.execute('SELECT actual FROM forecasts').fetchone()[0] is None
    svc.remember('AAPL',f.loc[:'2026-10-20'],forecast)
    with svc.store.db() as c:
        row=c.execute('SELECT entry,exit,actual FROM forecasts').fetchone();assert row['actual']==pytest.approx(row['exit']/row['entry']-1)

def test_fastapi_market_lifecycle_and_routes(tmp_path,monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from finopd_studio.market_hub.api import register_market
    monkeypatch.setenv('FINOPD_STATE_DIR',str(tmp_path));monkeypatch.delenv('FINOPD_FACTOR_MANIFEST',raising=False)
    monkeypatch.setattr(MarketService,'start',lambda self:None)
    app=FastAPI();register_market(app)
    app.state.market.store.put_symbols([{'symbol':'AAPL','name':'Apple','kind':'stock','exchange':'XNAS'}])
    with TestClient(app) as c:
        assert c.get('/v1/market/status').status_code==200
        assert c.get('/v1/market/universe?q=app').json()['total']==1
        assert c.post('/v1/market/jobs',json={'action':'analyze','symbol':'UNKNOWN'}).status_code==422
        j=c.post('/v1/market/jobs',json={'action':'analyze','symbol':'AAPL'}).json()
        assert c.post('/v1/market/jobs/'+j['id']+'/cancel').json()['status']=='cancelled'
        scan=c.post('/v1/market/jobs',json={'action':'scan','scope':'all'}).json()
        assert app.state.market.store.get('all_scan_enabled') is True
        c.post('/v1/market/jobs/'+scan['id']+'/cancel')
        assert app.state.market.store.get('all_scan_enabled') is False

def test_model_reports_withhold_unknown_sources(monkeypatch):
    from finopd_studio.market_hub.research import run_research
    monkeypatch.setenv('FINOPD_RESEARCH_MODEL_URL','http://test-model')
    seen=[]
    def transport(req):
        payload=json.loads(req.content);seen.append(payload)
        return httpx.Response(200,json={'choices':[{'message':{'content':'An invented statement [Z999].'}}],'usage':{'prompt_tokens':10,'completion_tokens':5}},request=req)
    original=httpx.Client
    monkeypatch.setattr(httpx,'Client',lambda **kwargs:original(transport=httpx.MockTransport(transport)))
    report=run_research({'symbol':'AAPL','quote':{'price':100},'fundamentals':{'peTTM':20},'news':[],'evidence':[{'id':'Q1'},{'id':'F1'}]},'Assess risk','en',lambda *a:None)
    assert report['status']=='unavailable' and len(report['sections'])==5
    assert all(s['status']=='unverified' for s in report['sections'])
    assert report['usage']['prompt_tokens']==50
    assert 'peTTM' not in seen[1]['messages'][1]['content']

def test_semantic_gate_does_not_upgrade_empirical_evidence():
    from finopd_studio.market_hub.research import semantic_issues
    assert semantic_issues('The forecast has a 90% confidence interval [M1].')
    assert semantic_issues('模型输出统计显著性。')
    assert not semantic_issues('这不是置信区间，且没有统计显著性检验。')
    assert not semantic_issues('An empirical range is not a confidence interval; no statistical significance was tested.')
