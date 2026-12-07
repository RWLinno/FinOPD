"""Behavioral checks for causal inference, execution timing and risk constraints."""
import json
import numpy as np
import pandas as pd
import pytest
from finopd_studio.quant.engine import analyze, allocate, backtest, risk_inputs, Parameters
from finopd_studio.quant.features import target
from finopd_studio.quant.api import CalculationRequest

@pytest.fixture(scope='module')
def frames():
    rng=np.random.default_rng(716);index=pd.bdate_range('2022-01-01',periods=500)
    common=rng.normal(.0004,.009,len(index));out={}
    for symbol in ('AAA','BBB'):
        close=100*np.exp(np.cumsum(common+rng.normal(0,.005,len(index))))
        out[symbol]=pd.DataFrame({'open':close*.999,'high':close*1.01,'low':close*.99,'close':close,'volume':rng.integers(100000,1000000,len(index))},index=index)
    return out

def test_forward_label_has_execution_delay():
    f=pd.DataFrame({'close':[100,110,120,130,140,150,160,170.]})
    assert target(f).iloc[0]==pytest.approx(160/110-1)
    assert target(f).iloc[-6:].isna().all()

def test_asof_excludes_future_and_parameters_recompute(frames):
    cutoff=frames['AAA'].index[-15];p=Parameters(simulations=512)
    first=analyze(frames,p,as_of=cutoff)
    altered={s:f.copy() for s,f in frames.items()}
    for f in altered.values():f.loc[f.index>cutoff,['open','high','low','close']]*=10
    second=analyze(altered,p,as_of=cutoff)
    assert first['calculation_id']==second['calculation_id']
    assert first['portfolio']==second['portfolio']
    assert first['backtest']==second['backtest']
    reordered=analyze(dict(reversed(list(frames.items()))),p,as_of=cutoff)
    assert reordered['calculation_id']==first['calculation_id']
    assert reordered['portfolio']==first['portfolio']
    third=analyze(frames,Parameters(capital=200000,simulations=512),as_of=cutoff)
    assert third['calculation_id']!=first['calculation_id']
    assert third['portfolio']['expected_pnl']==pytest.approx(2*first['portfolio']['expected_pnl'])
    assert first['portfolio']['annual_vol']<=p.target_vol+1e-5
    assert all(0<=s['target_weight']<=p.max_weight+1e-5 for s in first['securities'])
    json.dumps(first,allow_nan=False)

def test_optimizer_and_tail_scenarios_react_to_forecast():
    r=np.random.default_rng(6).normal(0,.01,(252,2));p=Parameters(simulations=512)
    cov,s=risk_inputs(r,np.array([.04,.02]),512,42)
    w,info=allocate(np.array([.04,.02]),cov,s,p)
    assert info['converged'] and w.sum()>0
    cov,s=risk_inputs(r,np.array([-.04,-.02]),512,42)
    low,_=allocate(np.array([-.04,-.02]),cov,s,p)
    assert low.sum()<w.sum()
    assert np.sqrt(w@cov@w*252)<=p.target_vol+1e-5

def test_pooled_private_forecast_is_causal_and_keeps_formulas_private(frames,tmp_path):
    from finopd_studio.pipeline.factors import load_manifest
    path=tmp_path/'private.jsonl';expr='$close / DELAY($close, 7) - 1.0012345'
    path.write_text(json.dumps({'name':'PRIVATE_TEST_ALPHA','expr':expr,'Information_Ratio_with_cost':1.})+'\n')
    private=load_manifest(path);cutoff=frames['AAA'].index[-15];p=Parameters(simulations=512,forecast_pooling='pooled')
    a=analyze(frames,p,as_of=cutoff,private=private)
    b=analyze({s:f.loc[:cutoff] for s,f in frames.items()},p,as_of=cutoff,private=private)
    assert a['portfolio']==b['portfolio'] and a['calculation_id']==b['calculation_id']
    encoded=json.dumps(a)
    assert expr not in encoded and 'PRIVATE_TEST_ALPHA' not in encoded and str(path) not in encoded

def test_ledger_enters_next_close_and_charges_fees(monkeypatch):
    import finopd_studio.quant.engine as engine
    monkeypatch.setattr(engine,'allocate',lambda *a:(np.array([1.]),{'converged':True}))
    index=pd.bdate_range('2022-01-01',periods=300)
    prices=pd.DataFrame({'AAA':100.},index=index);prices.iloc[270:]=200.
    forecasts=pd.DataFrame({'AAA':np.nan},index=index);forecasts.iloc[269:294]=.01
    free=backtest(prices,forecasts,Parameters(cost_bps=0))
    costly=backtest(prices,forecasts,Parameters(cost_bps=20))
    # The overnight doubling occurs before the first fill, so it cannot be earned.
    assert free['metrics']['total_return']==pytest.approx(0)
    assert costly['metrics']['total_return']==pytest.approx((1-.002)/(1+.002)-1)
    assert costly['cost_fraction']>0

def test_request_rejects_invalid_positions():
    with pytest.raises(ValueError):CalculationRequest(previous_weights={'JPM':float('nan')})
    with pytest.raises(ValueError):CalculationRequest(previous_weights={'JPM':.8,'GS':.8})
    with pytest.raises(ValueError):CalculationRequest(symbols=['JPM','JPM'])
