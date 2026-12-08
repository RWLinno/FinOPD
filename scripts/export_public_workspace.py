"""Allowlisted publication projection. No credentials, expressions or episode data."""
from __future__ import annotations
import argparse, datetime as dt, json, math, sqlite3
from pathlib import Path

CURATED='SPY QQQ AAPL MSFT NVDA AMZN GOOGL META TSLA JPM GS JNJ WMT CSCO UNH V MA XOM CVX HD PG KO PEP COST AVGO AMD NFLX CRM ORCL ABBV MRK BAC BRK.B CAT GE DIS INTC IBM BA NKE TMO'.split()
FORECAST_FIELDS='expected_return low_return high_return positive_after_cost_frequency cv_mae rank_ic direction_accuracy validation_observations training_rows session horizon_sessions model quality'.split()
TECH_FIELDS='rsi_14 macd macd_signal volatility_20 volatility_252 drawdown_252 average_dollar_volume_20 sma_20 sma_50 sma_200 momentum_20 momentum_60 momentum_252 observations'.split()
FUND_FIELDS='peTTM pbQuarterly psTTM netProfitMarginTTM operatingMarginTTM roeTTM revenueGrowthTTMYoy epsGrowthTTMYoy marketCapitalization 52WeekHigh 52WeekLow'.split()

def pick(data, keys): return {k:data[k] for k in keys if k in data}
def clean(value):
    if isinstance(value,dict):return {k:clean(v) for k,v in value.items()}
    if isinstance(value,list):return [clean(v) for v in value]
    if isinstance(value,float) and not math.isfinite(value):return None
    return value

def stock_projection(d):
    out=pick(d,'symbol name exchange kind sector market_cap market_cap_unit status updated_at'.split())
    out['quote']=pick(d.get('quote',{}),'price change_pct as_of source price_type'.split())
    out['forecast']=pick(d.get('forecast',{}),FORECAST_FIELDS)
    out['technicals']=pick(d.get('technicals',{}),TECH_FIELDS)
    out['fundamentals']=pick(d.get('fundamentals',{}),FUND_FIELDS)
    out['history']=[pick(x,['date','close']) for x in d.get('history',[])]
    out['earnings']=[pick(x,'period actual estimate surprisePercent'.split()) for x in d.get('earnings',[])[:4]]
    out['recommendations']=[pick(x,'period strongBuy buy hold sell strongSell'.split()) for x in d.get('recommendations',[])[:4]]
    out['risk']=pick(d.get('risk',{}),'historical_var_95_1d historical_cvar_95_1d cost_hurdle_5d decision'.split())
    # Publish source links, never copied article bodies or private research prompts.
    out['news']=[pick(x,'headline source url datetime'.split()) for x in d.get('news',[])[:4]]
    out['evidence']=[pick(x,'id source kind as_of url'.split()) for x in d.get('evidence',[]) if not x.get('url','').startswith('/')]
    research=d.get('research',{})
    out['research']={'model':research.get('model'),'status':research.get('status'),
        'sections':[pick(x,['role','title','sources','status']) for x in research.get('sections',[])]}
    return clean(out)

def main():
    p=argparse.ArgumentParser();p.add_argument('--runtime',default='runtime');p.add_argument('--output',default='pages/data');p.add_argument('--factor-selection');a=p.parse_args()
    root=Path(a.runtime);out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    # Read a consistent snapshot; no mutable job state or queued requests are exported.
    path=root.resolve()/'market_hub.sqlite3'
    if not path.is_file(): raise FileNotFoundError(path)
    # Permit SQLite to maintain its WAL sidecar during concurrent checkpoints;
    # query_only prohibits any changes to the database itself.
    db=sqlite3.connect(str(path),timeout=30)
    db.execute('PRAGMA query_only=ON');db.execute('BEGIN');stocks=[]
    for symbol in CURATED:
        row=db.execute('SELECT payload FROM details WHERE symbol=?',(symbol,)).fetchone()
        if row:stocks.append(stock_projection(json.loads(row[0])))
    universe=[];dates={};model_counts={};returns=[];exchanges={}
    for payload, in db.execute('SELECT payload FROM symbols ORDER BY symbol'):
        d=json.loads(payload)
        listing=pick(d,['symbol','name','exchange','kind','sector','status','market_cap'])
        listing['quote']=pick(d.get('quote',{}),['price','change_pct','as_of'])
        listing['forecast']=pick(d.get('forecast',{}),['expected_return','low_return','high_return','session','model','quality','rank_ic'])
        universe.append(listing)
        forecast=d.get('forecast',{});session=forecast.get('session')
        if session:
            dates[session]=dates.get(session,0)+1
            model=forecast.get('model','unknown');model_counts[model]=model_counts.get(model,0)+1
        if d.get('kind')=='stock':
            exchanges[d.get('exchange','Other')]=exchanges.get(d.get('exchange','Other'),0)+1
        change=d.get('quote',{}).get('change_pct')
        if session and isinstance(change,(float,int)) and math.isfinite(change):returns.append(change)
    memory=db.execute('SELECT count(*),sum(actual IS NOT NULL) FROM forecasts').fetchone()
    db.rollback();db.close()
    runs=[]
    for name,title,split in [('quant_holdout_private','Factor ensemble','held-out'),('quant_holdout_public','Price ensemble','held-out'),('quant_current_selected','Factor ensemble','development monitor')]:
        path=root/(name+'.json')
        if not path.exists():continue
        d=json.loads(path.read_text());bt=d['backtest']
        runs.append({'id':d['calculation_id'],'name':title,'split':split,'session':d['session'],
            'symbols':d['symbols'],'parameters':d['parameters'],
            'metrics':bt['metrics'],'benchmark_metrics':bt['benchmark_metrics'],
            'curve':bt['curve'],'cost_fraction':bt['cost_fraction'],'rebalance_count':bt['rebalance_count'],
            'protocol':bt['protocol'],'factor_count':8 if d['provenance']['private_factors'] else 0,
            'policy_model_used':d['provenance']['policy_model_used'],
            'allocation':[{'symbol':r['symbol'],'weight':r['target_weight']} for r in d['securities']]})
    factors={}
    if a.factor_selection:
        f=json.loads(Path(a.factor_selection).read_text())
        factors=pick(f,['selection_end','input_candidates','valid_candidates','selected_training_ic','manifest_sha256','test_or_validation_used'])
        factors['selected_count']=len(f['selected_training_ic'])
    policy=json.loads(Path('experiments/policy_evaluation.json').read_text())
    dataset={'version':'0.5.0','generated_at':dt.datetime.now(dt.timezone.utc).isoformat(),
        'stocks':stocks,'runs':runs,'factors':factors,
        'coverage':{'directory':len(universe),'by_session':dates,'models':model_counts,'exchanges':exchanges,
            'memory_records':memory[0],'memory_matured':memory[1] or 0},
        'breadth':{'observations':len(returns),'advancing':sum(x>0 for x in returns),'declining':sum(x<0 for x in returns),
            'unchanged':sum(x==0 for x in returns),'scope':'available security snapshots; mixed observation dates'},
        'policy':{'model':'Qwen3.5-9B','adapter_checkpoint':48,'role':'research + separately evaluated exposure policy',
            'validation':policy['validation'],'test':policy['test'],'deployment_gate':policy['deployment_gate']},
        'workspace_url':'https://finopd-research-2027.meanderinghawthorn4.chatgpt.site/market.html',
        'publication':'Curated market chart series and calculated aggregates. Stock screening uses the complete directory; model research opens the connected desk.'}
    (out/'workspace.json').write_text(json.dumps(clean(dataset),ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
    (out/'universe.json').write_text(json.dumps(universe,ensure_ascii=False,separators=(',',':'))+'\n')
    print(json.dumps({'stocks':len(stocks),'directory':len(universe),'runs':len(runs),'output':str(out)}))

if __name__=='__main__':main()
