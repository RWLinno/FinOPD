"""Causal numerical stock research. No fabricated prices or fixed recommendations."""
import math
import numpy as np
import pandas as pd
from ..quant.engine import forecasting


def safe(v):
    try:return float(v) if math.isfinite(float(v)) else None
    except (TypeError,ValueError):return None

def numerical(frame,private=None,cost_bps=12.5):
    f=frame.sort_index();p=f.close;returns=p.pct_change().dropna();n=len(f)
    delta=p.diff();up=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean();down=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean();rsi=100-100/(1+up/(down+1e-12))
    macd=p.ewm(span=12,adjust=False).mean()-p.ewm(span=26,adjust=False).mean();signal=macd.ewm(span=9,adjust=False).mean()
    technicals={'rsi_14':safe(rsi.iloc[-1]),'macd':safe(macd.iloc[-1]),'macd_signal':safe(signal.iloc[-1]),'volatility_20':safe(returns.tail(20).std()*np.sqrt(252)),'volatility_252':safe(returns.tail(252).std()*np.sqrt(252)),'drawdown_252':safe(1-p.iloc[-1]/p.tail(252).max()),'average_dollar_volume_20':safe((f.close*f.volume).tail(20).mean()),'observations':n}
    for horizon in [20,50,200]:technicals['sma_'+str(horizon)]=safe(p.tail(horizon).mean()) if n>=horizon else None
    for horizon in [20,60,252]:technicals['momentum_'+str(horizon)]=safe(p.iloc[-1]/p.iloc[-horizon-1]-1) if n>horizon else None
    model=None;raw=None
    if n>=480:
        try:raw=forecasting(f,private,cost_bps);model='rolling-ridge-hgb-v1'
        except (ValueError,IndexError):pass
    if raw is not None:
        forecast={k:v for k,v in raw.items() if k not in {'oof','residuals','features'}}
        forecast['quality']='positive_validation_ic' if raw['rank_ic']>0 and raw['validation_observations']>=60 else 'unvalidated_edge'
        forecast['method']='Purged rolling ridge / histogram gradient boosting'
    else:
        blocks=p.shift(-6)/p.shift(-1)-1;blocks=blocks.dropna().to_numpy();drift=float(returns.ewm(span=min(60,len(returns)),adjust=False).mean().iloc[-1])*len(returns)/(len(returns)+1000)
        expected=(1+drift)**5-1;residual=blocks-np.mean(blocks);low,high=np.quantile(residual,[.05,.95])+expected
        forecast={'expected_return':expected,'low_return':float(low),'high_return':float(high),'positive_after_cost_frequency':float(np.mean(expected+residual>2*cost_bps/1e4)),'cv_mae':None,'rank_ic':None,'direction_accuracy':None,'validation_observations':0,'training_rows':len(returns),'quality':'limited_history_prior','drivers':[],'method':'Shrinkage return prior; no out-of-sample skill claim'};model='shrinkage-return-prior-v1'
    forecast.update(session=str(f.index[-1].date()),horizon_sessions=5,execution='observe close t; enter close t+1; exit close t+6',model=model,interval_kind='Empirical 5th–95th percentile residual range; not a confidence interval',formal_significance_test=None)
    daily=returns.tail(252).to_numpy();var=-np.quantile(daily,.05);cvar=-np.mean(daily[daily<=np.quantile(daily,.05)])
    flags=[]
    if technicals['average_dollar_volume_20']<1000000:flags.append('Low average dollar volume; execution costs may be materially higher')
    if technicals['volatility_20'] and technicals['volatility_20']>.6:flags.append('High recent realized volatility')
    if forecast['low_return']<0:flags.append('Empirical forecast range includes losses')
    if forecast['quality']!='positive_validation_ic':flags.append('No positive rolling validation edge established')
    if n<480:flags.append('Short history; forecast uses a statistical prior instead of the rolling ensemble')
    risk={'flags':flags,'historical_var_95_1d':max(0,float(var)),'historical_cvar_95_1d':max(0,float(cvar)),'cost_hurdle_5d':2*cost_bps/1e4,'evidence_gate':bool(forecast['quality']=='positive_validation_ic' and forecast['low_return']>2*cost_bps/1e4 and technicals['average_dollar_volume_20']>=1000000),'decision':'review' if forecast['quality']=='positive_validation_ic' else 'watch','orders_executed':False}
    return {'forecast':forecast,'technicals':technicals,'risk':risk,'history':[{'date':str(d.date()),'close':float(v)} for d,v in p.tail(504).items()]}

def headline_statistics(news):
    positive={'beat','beats','growth','rises','upgrade','profit','record','surge','raises','outperform'};negative={'miss','misses','cuts','lawsuit','probe','falls','downgrade','loss','fraud','decline'}
    import re
    counts=[]
    for row in news:
        words=set(re.findall(r'[a-z]+',row.get('headline','').lower()));counts.append(len(words&positive)-len(words&negative))
    return {'headline_count':len(counts),'positive_headlines':sum(x>0 for x in counts),'negative_headlines':sum(x<0 for x in counts),'neutral_headlines':sum(x==0 for x in counts),'method':'Transparent keyword balance, not a validated sentiment classifier'}
