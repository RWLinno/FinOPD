"""Reconcile a saved historical run into asset P&L and transaction costs."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd

def reconcile(result,cache):
    symbols=result['symbols'];bt=result['backtest'];dates=pd.DatetimeIndex([x['date'] for x in bt['curve']]);prices=pd.DataFrame({s:pd.read_csv(Path(cache)/(s+'.csv'),index_col='date',parse_dates=True)['close'] for s in symbols}).loc[dates]
    target={pd.Timestamp(x['date']):np.array(x['weights']) for x in bt['targets']};cost=result['parameters']['cost_bps']/1e4
    cash=1.;shares=np.zeros(len(symbols));pending=None;previous=prices.iloc[0].to_numpy();pnl=np.zeros(len(symbols));fees=np.zeros(len(symbols));rows=[]
    for j,(date,row) in enumerate(prices.iterrows()):
        p=row.to_numpy();change=shares*(p-previous);pnl+=change;dayfee=np.zeros(len(symbols));mark=cash+shares@p
        if pending is not None:
            old=shares*p;fee=0.
            for _ in range(5):desired=pending*(mark-fee);fee=float(np.abs(desired-old).sum()*cost)
            dayfee=np.abs(desired-old)*cost;fees+=dayfee;shares=desired/p;cash=mark-fee-desired.sum();pending=None
        if date in target:pending=target[date]
        if j==len(prices)-1:
            charge=shares*p*cost;fees+=charge;dayfee+=charge;cash+=shares@p-charge.sum();shares*=0
        equity=float(cash+shares@p);rows.append({'date':str(date.date()),'equity':equity,'pnl':change.tolist(),'fees':float(dayfee.sum()),'weights':(shares*p/equity).tolist()});previous=p
    actual=bt['metrics']['total_return'];net=pnl.sum()-fees.sum();assert abs(net-actual)<1e-9
    monthly={}
    for r in rows:
        k=r['date'][:7];monthly[k]=monthly.get(k,0)+sum(r['pnl'])-r['fees']
    return {'source_calculation_id':result['calculation_id'],'period':{'start':str(dates[0].date()),'end':str(dates[-1].date())},'net_return':net,'gross_asset_pnl_fraction':pnl.sum(),'transaction_cost_fraction':fees.sum(),'benchmark_return':bt['benchmark_metrics']['total_return'],'active_return':net-bt['benchmark_metrics']['total_return'],'capital_example':100000,'ending_equity_example':100000*(1+net),'symbols':symbols,'by_asset':[{'symbol':s,'gross_pnl_fraction':float(pnl[i]),'allocated_fees_fraction':float(fees[i]),'net_contribution_fraction':float(pnl[i]-fees[i]),'mean_weight':float(np.mean([r['weights'][i] for r in rows])),'asset_period_return':float(prices.iloc[-1,i]/prices.iloc[1,i]-1)} for i,s in enumerate(symbols)],'monthly_pnl_fraction_of_initial':monthly,'reconciliation_error':float(net-actual),'policy_model_used':result['provenance']['policy_model_used'],'note':'Arithmetic attribution relative to initial capital. Saved target weights replayed exactly; this explains the old run and does not select a new strategy.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--result',required=True);p.add_argument('--cache',default='runtime/market');p.add_argument('--output',required=True);a=p.parse_args();r=reconcile(json.loads(Path(a.result).read_text()),a.cache);Path(a.output).write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k in ['net_return','gross_asset_pnl_fraction','transaction_cost_fraction','by_asset','monthly_pnl_fraction_of_initial']},indent=2))
