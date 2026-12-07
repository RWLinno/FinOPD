import asyncio
import datetime as dt
import json
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from finopd_studio.app import create_app
from finopd_studio.briefs import BriefStore, generate_brief
from finopd_studio.config import Settings
from finopd_studio.data import CutoffGuard
from finopd_studio.forecast import forecast
from finopd_studio.market import last_completed_session
from finopd_studio.service import StudioService
from finopd_studio.vendor.finvl.factors.dsl_engine import FactorDSL

def test_private_factor_source_never_leaves_server(tmp_path):
    path = tmp_path / "private.jsonl"
    expr = "$close / DELAY($close, 37) - 0.999123456"
    path.write_text(json.dumps({"name": "SECRET_ALPHA_NAME", "expr": expr,
                                "Information_Ratio_with_cost": 1.0})+'\n')
    svc = StudioService(Settings(factor_manifest=path, today_override="2026-12-07"))
    c = TestClient(create_app(svc))
    reply = c.post('/v1/analyze', json={"ticker":"SYNTH-TREND","as_of_date":"2026-06-30"})
    assert reply.status_code == 200
    assert 'SECRET_ALPHA_NAME' not in reply.text and expr not in reply.text
    assert str(path) not in reply.text
    factors = reply.json()['factor_evidence']['top']
    assert factors and all(f['expr']=='withheld' for f in factors)

def test_calendar_holiday_weekend_and_early_close():
    assert str(last_completed_session('2026-11-27T18:10:00Z')) == '2026-11-25'
    assert str(last_completed_session('2026-11-27T18:30:00Z')) == '2026-11-27'
    assert str(last_completed_session('2026-12-07T13:00:00Z')) == '2026-12-04'

def test_forecast_cutoff_invariant(service):
    raw,_=service.data.load('SYNTH-TREND',dt.date(2025,6,30))
    guard=CutoffGuard(dt.date(2026,12,7))
    one=forecast(guard.apply(raw,dt.date(2025,6,30),750).df)
    raw.loc[raw.index > '2025-06-30','close'] *= 100
    two=forecast(guard.apply(raw,dt.date(2025,6,30),750).df)
    assert one == two and one['available']

def test_private_dsl_cannot_reach_python_objects():
    engine=FactorDSL()
    with pytest.raises(ValueError):
        engine._eval_expr("np.__dict__", {"np": np})
    with pytest.raises(ValueError):
        engine._eval_expr("(1).__class__.__base__.__subclasses__()", {})

def test_daily_rejects_stale_data(service,tmp_path):
    with pytest.raises(ValueError,match='Stale series'):
        asyncio.run(generate_brief(StudioService(Settings(today_override='2026-12-07')),BriefStore(tmp_path),'SYNTH-TREND',dt.date(2026,12,4)))

def test_report_persistence_and_unmatured_memory(tmp_path):
    store=BriefStore(tmp_path)
    r={'ticker':'TEST','session':'2025-01-02','synthetic':False,
       'analysis':{'decision':{'action':'buy','position_pct':.5}}}
    key=store.put(r)
    assert store.put(r)==key and len(store.list())==1
    f=pd.DataFrame({'close':np.arange(100.,141.)},index=pd.bdate_range('2025-01-02',periods=41))
    assert not store.matured_memory('TEST',f,dt.date(2025,1,15))
    m=store.matured_memory('TEST',f,dt.date(2025,3,1))
    assert len(m)==1 and m[0]['horizon_end'] < '2025-03-01'

def test_authenticated_api_and_market_gate(service,tmp_path,monkeypatch):
    monkeypatch.setenv('FINOPD_STATE_DIR',str(tmp_path))
    monkeypatch.setenv('FINOPD_API_TOKEN','local-test-token')
    c=TestClient(create_app(service))
    assert c.get('/v1/desk').status_code==401
    h={'Authorization':'Bearer local-test-token'}
    assert c.get('/v1/desk',headers=h).status_code==200
    assert c.post('/v1/briefs',headers=h,json={'ticker':'000001','market':'CN'}).status_code==422

def test_model_response_retains_checkpoint_identity(monkeypatch):
    import httpx
    from finopd_studio.llm.openai_compat import OpenAICompatProvider
    digest='a'*64
    response=httpx.Response(200,request=httpx.Request('POST','http://local/v1/chat/completions'),
        json={'model':'candidate','adapter_sha256':digest,'choices':[{'message':{'content':'{"stance":"neutral"}'}}]})
    monkeypatch.setattr(httpx,'post',lambda *a,**k:response)
    result=OpenAICompatProvider('http://local/v1','','candidate').complete_json('s','u',timeout_s=1)
    assert result.adapter_sha256==digest and result.model=='candidate'

def test_market_retry_and_snapshot_isolation():
    from finopd_studio.data.providers import YFinanceProvider
    class Feed:
        calls=0
        def download(self,*a,**k):
            self.calls+=1
            return pd.DataFrame() if self.calls==1 else pd.DataFrame({'close':[100.]})
    p=YFinanceProvider(False);p.enabled=True;p._yf=Feed()
    one,_=p.load('TEST',dt.date(2025,1,2));one.iloc[0,0]=999
    two,_=p.load('TEST',dt.date(2025,1,2))
    assert p._yf.calls==2 and two.iloc[0,0]==100
