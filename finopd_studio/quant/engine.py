"""Causal forecasting, tail-risk simulation, constrained allocation and trade ledger."""
from dataclasses import dataclass
import hashlib,json,time
import numpy as np
import pandas as pd
import cvxpy as cp
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.covariance import LedoitWolf
from .features import features,target

ENGINE_VERSION='quant-engine-0.3.2'

@dataclass
class Parameters:
    capital: float=100000
    target_vol: float=.12
    max_weight: float=.30
    risk_aversion: float=6.
    cost_bps: float=12.5
    simulations: int=4096
    seed: int=42
    forecast_pooling: str='individual'

def fit_models(x,y):
    lo=np.quantile(x,.01,axis=0);hi=np.quantile(x,.99,axis=0)
    scaler=StandardScaler();z=scaler.fit_transform(np.clip(x,lo,hi))
    ridge=Ridge(alpha=30.).fit(z,y)
    tree=HistGradientBoostingRegressor(max_iter=70,max_leaf_nodes=7,min_samples_leaf=30,l2_regularization=10.,learning_rate=.05,early_stopping=False,random_state=42).fit(z,y)
    def predict(xx):
        zz=scaler.transform(np.clip(xx,lo,hi));return .5*ridge.predict(zz)+.5*tree.predict(zz)
    return predict,scaler,ridge,(lo,hi)

def design(frame,private=None):
    x=features(frame)
    if private is not None:
        from ..vendor.finvl.factors.dsl_engine import FactorDSL
        dsl=FactorDSL()
        for record in private.records:
            try:s=dsl.evaluate(record.expr,frame).replace([np.inf,-np.inf],np.nan)
            except Exception as exc:raise ValueError(f'Private factor {record.index:03d} evaluation failed') from exc
            z=(s-s.rolling(120,min_periods=40).mean())/(s.rolling(120,min_periods=40).std()+1e-8)
            x[f'factor_{record.index:03d}']=z.clip(-8,8)
    return x.replace([np.inf,-np.inf],np.nan).dropna()

def forecasting(frame,private=None,cost_bps=12.5):
    x=design(frame,private)
    y=target(frame).reindex(x.index);n=len(x)
    if n<300:raise ValueError('At least 360 completed price observations are required')
    values=x.to_numpy(float);targets=y.to_numpy(float);oof=np.full(n,np.nan)
    first=max(240,n-126)
    for start in range(first,n-6,21):
        stop=min(start+21,n-6);train_end=start-6
        xx=values[max(0,train_end-500):train_end];yy=targets[max(0,train_end-500):train_end]
        predictor,*_=fit_models(xx,yy);oof[start:stop]=predictor(values[start:stop])
    mask=np.isfinite(oof)&np.isfinite(targets);residual=targets[mask]-oof[mask]
    # Final fit only admits matured labels; final x has no label.
    mature=np.flatnonzero(np.isfinite(targets));mature=mature[-500:]
    predictor,scaler,ridge,bounds=fit_models(values[mature],targets[mature])
    prediction=float(predictor(values[-1:])[0]);pwin=float(np.mean(prediction+residual>2*cost_bps/1e4))
    lo,hi=np.quantile(residual,[.05,.95])+prediction
    contribution=.5*ridge.coef_*scaler.transform(np.clip(values[-1:],*bounds))[0]
    drivers=sorted([{'name':name,'contribution':float(v),'value':float(x.iloc[-1][name])} for name,v in zip(x.columns,contribution)],key=lambda r:-abs(r['contribution']))[:8]
    ic=float(spearmanr(oof[mask],targets[mask]).statistic) if mask.sum()>10 else 0.
    if not np.isfinite(ic):ic=0.
    return {'expected_return':prediction,'low_return':float(lo),'high_return':float(hi),'positive_after_cost_frequency':pwin,'cv_mae':float(np.mean(abs(residual))),'rank_ic':ic,'direction_accuracy':float(np.mean((oof[mask]>0)==(targets[mask]>0))),'validation_observations':int(mask.sum()),'training_rows':len(mature),'feature_count':len(x.columns),'drivers':drivers,'features':{k:float(v) for k,v in features(frame).iloc[-1].items()},'oof':pd.Series(oof,index=x.index),'residuals':residual,'training_last_label_date':str(frame.index[-1].date())}

def pooled_forecasting(frames,private=None,cost_bps=12.5):
    """Shared anonymous cross-asset fit; each date fold purges all assets together."""
    symbols=sorted(frames);matrices={s:design(frames[s],private) for s in symbols}
    dates=matrices[symbols[0]].index
    for matrix in matrices.values():dates=dates.intersection(matrix.index)
    if len(dates)<300:raise ValueError('Insufficient aligned feature history')
    values={s:matrices[s].reindex(dates).to_numpy() for s in symbols}
    targets={s:target(frames[s]).reindex(dates).to_numpy() for s in symbols}
    n=len(dates);oof={s:np.full(n,np.nan) for s in symbols}
    for start in range(max(240,n-126),n-6,21):
        end=start-6;begin=max(0,end-500);stop=min(start+21,n-6)
        predictor,*_=fit_models(np.concatenate([values[s][begin:end] for s in symbols]),np.concatenate([targets[s][begin:end] for s in symbols]))
        for s in symbols:oof[s][start:stop]=predictor(values[s][start:stop])
    ids={s:np.flatnonzero(np.isfinite(targets[s]))[-500:] for s in symbols}
    predictor,scaler,ridge,bounds=fit_models(np.concatenate([values[s][ids[s]] for s in symbols]),np.concatenate([targets[s][ids[s]] for s in symbols]))
    result={}
    for s in symbols:
        mask=np.isfinite(oof[s])&np.isfinite(targets[s]);residual=targets[s][mask]-oof[s][mask]
        prediction=float(predictor(values[s][-1:])[0]);lo,hi=np.quantile(residual,[.05,.95])+prediction
        contribution=.5*ridge.coef_*scaler.transform(np.clip(values[s][-1:],*bounds))[0]
        drivers=sorted([{'name':name,'contribution':float(v),'value':float(matrices[s].loc[dates[-1],name])} for name,v in zip(matrices[s].columns,contribution)],key=lambda r:-abs(r['contribution']))[:8]
        ic=float(spearmanr(oof[s][mask],targets[s][mask]).statistic);ic=ic if np.isfinite(ic) else 0.
        result[s]={'expected_return':prediction,'low_return':float(lo),'high_return':float(hi),'positive_after_cost_frequency':float(np.mean(prediction+residual>2*cost_bps/1e4)),'cv_mae':float(np.mean(abs(residual))),'rank_ic':ic,'direction_accuracy':float(np.mean((oof[s][mask]>0)==(targets[s][mask]>0))),'validation_observations':int(mask.sum()),'training_rows':sum(map(len,ids.values())),'feature_count':len(matrices[s].columns),'drivers':drivers,'features':{k:float(v) for k,v in features(frames[s]).iloc[-1].items()},'oof':pd.Series(oof[s],index=dates),'residuals':residual,'training_last_label_date':str(dates[-1].date())}
    return result

def risk_inputs(returns,mu,simulations,seed):
    r=np.asarray(returns,float)[-252:];r=r[np.isfinite(r).all(axis=1)]
    cov=LedoitWolf().fit(r).covariance_;cov=(cov+cov.T)/2+np.eye(r.shape[1])*1e-10
    rng=np.random.default_rng(seed);centered=r-r.mean(axis=0)
    # Synchronous 5-session blocks preserve cross-asset dependence and serial clusters.
    starts=rng.integers(0,max(1,len(r)-4),size=simulations)
    scenarios=np.stack([centered[i:i+5].sum(axis=0) for i in starts])+mu
    return cov,scenarios

def allocate(mu,cov,scenarios,params,previous=None):
    n=len(mu);previous=np.zeros(n) if previous is None else np.asarray(previous,float)
    cost=params.cost_bps/1e4
    def cvar(w):
        losses=-(scenarios@w);return float(np.mean(losses[losses>=np.quantile(losses,.95)]))
    def objective(w):return 100*(-mu@w+params.risk_aversion*5*(w@cov@w)+.15*cvar(w)+cost*np.abs(w-previous).sum())
    variable=cp.Variable(n);threshold=cp.Variable();variance=cp.quad_form(variable,cp.psd_wrap(cov))
    tail=threshold+cp.sum(cp.pos(-scenarios@variable-threshold))/(.05*len(scenarios))
    risk_transform=np.linalg.cholesky(cov).T*np.sqrt(252)
    problem=cp.Problem(cp.Minimize(-mu@variable+5*params.risk_aversion*variance+.15*tail+cost*cp.norm1(variable-previous)),[variable>=0,variable<=params.max_weight,cp.sum(variable)<=1,cp.norm(risk_transform@variable,2)<=params.target_vol])
    try:
        problem.solve(solver='CLARABEL',max_iter=150,tol_gap_abs=1e-8,tol_feas=1e-8,tol_gap_rel=1e-8)
        status=str(problem.status);iterations=int(problem.solver_stats.num_iters or 0)
    except cp.error.SolverError:
        status='solver_error';iterations=0
    w=np.maximum(variable.value,0) if variable.value is not None else np.zeros(n)
    w[w<1e-8]=0;vol=float(np.sqrt(252*(w@cov@w)))
    feasible=bool(np.isfinite(w).all() and w.sum()<=1.00001 and w.max()<=params.max_weight+1e-5 and vol<=params.target_vol+1e-5)
    converged=status=='optimal' and feasible
    if not converged:w=np.zeros(n)
    return w,{'converged':converged,'message':status,'solver':'CLARABEL','iterations':iterations,'objective':float(objective(w)),'tail_loss_95':max(0,cvar(w))}

def performance(equity,dates):
    e=np.asarray(equity,float);r=e[1:]/e[:-1]-1;peak=np.maximum.accumulate(e)
    return {'total_return':float(e[-1]/e[0]-1),'annual_return':float((e[-1]/e[0])**(252/max(1,len(r)))-1),'sharpe':float(r.mean()/(r.std(ddof=1)+1e-12)*np.sqrt(252)),'max_drawdown':float((1-e/peak).max()),'annual_vol':float(r.std(ddof=1)*np.sqrt(252)),'observations':len(r),'start':str(dates[0].date()),'end':str(dates[-1].date())}

def backtest(prices,predictions,params):
    valid=predictions.notna().all(axis=1);dates=predictions.index[valid]
    if len(dates)<20:return {'available':False}
    calendar=prices.index;first=calendar.get_loc(dates[0]);last=min(calendar.get_loc(dates[-1])+6,len(calendar)-1)
    dates=calendar[first:last+1];p=prices.to_numpy();r=prices.pct_change(fill_method=None)
    cash=1.;shares=np.zeros(p.shape[1]);pending=None;eq=[1.];turnover=0.;fees=0.;targets=[]
    # All trades use next-close prices; shares drift naturally between rebalances.
    for j,date in enumerate(dates):
        i=first+j;mark=cash+shares@p[i]
        if pending is not None:
            old=shares*p[i];fee=0.
            for _ in range(5):
                desired=pending*(mark-fee);fee=float(np.abs(desired-old).sum()*params.cost_bps/1e4)
            shares=desired/p[i];cash=mark-fee-desired.sum();fees+=fee;turnover+=float(np.abs(desired-old).sum());pending=None
        if j%5==0 and date in predictions.index and predictions.loc[date].notna().all() and j<len(dates)-2:
            mu=predictions.loc[date].to_numpy();cov,s=risk_inputs(r.iloc[max(1,i-252):i+1],mu,256,params.seed+j)
            current=shares*p[i]/max(cash+shares@p[i],1e-9);pending,info=allocate(mu,cov,s,params,current);targets.append({'date':str(date.date()),'weights':pending.tolist(),'converged':info['converged']})
        if j==len(dates)-1:
            fee=float(shares@p[i]*params.cost_bps/1e4);cash+=shares@p[i]-fee;shares*=0;fees+=fee
        eq.append(float(cash+shares@p[i]))
    # Baseline also enters next close and exits at the final close.
    b=np.ones(len(dates)+1);buy=p[first+1];b[2:]=(p[first+1:last+1]/buy).mean(axis=1)*(1-params.cost_bps/1e4);b[-1]*=(1-params.cost_bps/1e4)
    dd=1-np.asarray(eq)/np.maximum.accumulate(eq)
    return {'available':True,'protocol':'purged rolling forecasts; 5-session rebalance; next-close execution; cash/share ledger','metrics':performance(eq,[dates[0],*dates]),'benchmark_metrics':performance(b,[dates[0],*dates]),'curve':[{'date':str(d.date()),'strategy':float(v),'benchmark':float(bv),'drawdown':float(dv)} for d,v,bv,dv in zip(dates,eq[1:],b[1:],dd[1:])],'rebalance_count':len(targets),'optimizer_failures':sum(not x['converged'] for x in targets),'turnover':turnover,'cost_fraction':fees,'targets':targets,'selection_on_this_window':False}

def analyze(frames,params=None,previous=None,as_of=None,progress=None,private=None):
    params=params or Parameters();progress=progress or (lambda *a:None);start=time.perf_counter();symbols=sorted(frames)
    frames={k:frames[k].loc[:pd.Timestamp(as_of)].copy() if as_of else frames[k].copy() for k in symbols}
    common=frames[symbols[0]].index
    for f in frames.values():common=common.intersection(f.index)
    if len(common)<360:raise ValueError('Insufficient aligned history across selected symbols')
    frames={s:f.reindex(common) for s,f in frames.items()};prices=pd.DataFrame({s:f.close for s,f in frames.items()})
    forecasts={};predictions=pd.DataFrame(index=common)
    if params.forecast_pooling=='pooled':
        progress('forecast',.2,'Shared cross-asset model');forecasts=pooled_forecasting(frames,private,params.cost_bps)
        for s in symbols:predictions[s]=forecasts[s]['oof']
    else:
        for i,(s,f) in enumerate(frames.items()):
            progress('forecast',i/len(symbols),s);forecasts[s]=forecasting(f,private,params.cost_bps);predictions[s]=forecasts[s]['oof']
    mu=np.array([forecasts[s]['expected_return'] for s in symbols]);returns=prices.pct_change(fill_method=None).dropna()
    cov,scenarios=risk_inputs(returns,mu,params.simulations,params.seed);old=np.array([(previous or {}).get(s,0.) for s in symbols])
    progress('allocation',.72,'Solving constrained allocation');weights,solver=allocate(mu,cov,scenarios,params,old)
    losses=-(scenarios@weights);var=float(np.quantile(losses,.95));cvar=float(np.mean(losses[losses>=var]));sd=np.sqrt(np.diag(cov));corr=cov/np.outer(sd,sd)
    variance=float(weights@cov@weights);risk_contribution=weights*(cov@weights)/(variance+1e-15)
    hist,bins=np.histogram(scenarios@weights,bins=36);portfolio_return=scenarios@weights
    progress('backtest',.85,'Running rolling execution ledger');bt=backtest(prices,predictions,params)
    securities=[]
    for i,s in enumerate(symbols):
        f=forecasts[s];last=float(prices[s].iloc[-1]);securities.append({'symbol':s,'price':last,'change':float(prices[s].iloc[-1]/prices[s].iloc[-2]-1),'forecast':{k:v for k,v in f.items() if k not in ('oof','residuals','features')},'policy_features':f['features'],'annual_vol':float(sd[i]*np.sqrt(252)),'target_weight':float(weights[i]),'previous_weight':float(old[i]),'risk_contribution':float(risk_contribution[i]),'target_shares':int(np.floor(weights[i]*params.capital/last)),'trade_shares':int(np.floor(weights[i]*params.capital/last)-np.floor(old[i]*params.capital/last)),'target_value':float(weights[i]*params.capital),'history':[{'date':str(d.date()),'close':float(v)} for d,v in prices[s].iloc[-126:].items()]})
    fingerprints={s:hashlib.sha256(f.to_csv().encode()).hexdigest() for s,f in frames.items()}
    result={'engine_version':ENGINE_VERSION,'session':str(common[-1].date()),'symbols':symbols,'parameters':vars(params),'securities':securities,'portfolio':{'cash_weight':float(1-weights.sum()),'expected_5d_return':float(mu@weights),'annual_vol':float(np.sqrt(variance*252)),'var_95_5d':max(0,var),'cvar_95_5d':max(0,cvar),'probability_loss':float(np.mean(portfolio_return<0)),'estimated_trade_cost':float(np.abs(weights-old).sum()*params.capital*params.cost_bps/1e4),'expected_pnl':float(mu@weights*params.capital),'solver':solver},'correlation':corr.tolist(),'distribution':[{'low':float(bins[i]),'high':float(bins[i+1]),'count':int(hist[i])} for i in range(len(hist))],'backtest':bt,'provenance':{'input_sha256':fingerprints,'private_factors':private is not None,'factor_hash':private.sha256 if private else None,'model':'50% ridge + 50% histogram gradient boosting','forecast_horizon':5,'execution':'next close','simulation_method':'synchronous 5-day historical blocks centered at forecast means','simulations':params.simulations,'news_feed':False,'policy_model_used':False,'cutoff_enforced':True,'calibration':'empirical purged out-of-fold residuals; coverage not guaranteed'},'calculation_seconds':round(time.perf_counter()-start,3)}
    result['calculation_id']=hashlib.sha256(json.dumps({'input':fingerprints,'params':vars(params),'previous':previous,'factors':result['provenance']['factor_hash'],'engine':ENGINE_VERSION},sort_keys=True).encode()).hexdigest()[:20]
    result['provenance']['forecast_pooling']=params.forecast_pooling
    result['provenance']['model']=params.forecast_pooling+' · '+result['provenance']['model']
    # Reject NaN/Infinity before results reach UI or storage.
    json.dumps(result,allow_nan=False);progress('complete',1.,'Complete');return result
