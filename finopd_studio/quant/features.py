"""Causal public OHLCV features. Fitted transforms never see prediction targets."""
import numpy as np
import pandas as pd

from .feature_contract import FEATURES

def features(frame):
    f=frame.rename(columns=str.lower).copy(); c=f.close.astype(float);r=c.pct_change(fill_method=None)
    x=pd.DataFrame(index=f.index)
    for n in (1,5,10,20,60):x[f'momentum_{n}']=c.pct_change(n,fill_method=None)
    for n in (5,20,60):x[f'volatility_{n}']=r.rolling(n).std()*np.sqrt(252)
    x['downside_vol']=r.clip(upper=0).pow(2).rolling(20).mean().pow(.5)*np.sqrt(252)
    x['range_fraction']=(f.high-f.low)/c
    x['body_fraction']=(c-f.open)/c
    v=f.volume.astype(float).replace(0,np.nan)
    x['volume_z']=(v-v.rolling(20).mean())/(v.rolling(20).std()+1)
    x['volume_trend']=v.rolling(5).mean()/(v.rolling(20).mean()+1)-1
    x['price_z']=(c-c.rolling(20).mean())/(c.rolling(20).std()+1e-8)
    x['sma_gap']=c/c.rolling(50).mean()-1
    up=r.clip(lower=0).rolling(14).mean();down=(-r.clip(upper=0)).rolling(14).mean()
    x['rsi']=up/(up+down+1e-8)-.5
    x['drawdown_60']=c/c.rolling(60).max()-1
    x['skew_20']=r.rolling(20).skew()
    x['return_autocorr']=r.rolling(30).corr(r.shift(1))
    x['range_position']=(c-f.low.rolling(20).min())/(f.high.rolling(20).max()-f.low.rolling(20).min()+1e-8)-.5
    return x.replace([np.inf,-np.inf],np.nan)

def from_panel_csv(path):
    raw=pd.read_csv(path,parse_dates=['date']);out={}
    for symbol,f in raw.groupby('ticker'):
        f=f.sort_values('date').set_index('date')
        if 'adj close' in f:
            ratio=f['adj close']/f.close
            for col in ('open','high','low','close'):f[col]=f[col]*ratio
        out[symbol]=f[['open','high','low','close','volume']].astype(float)
    return out

def target(frame,horizon=5):
    # Observation at close t; execution close t+1, exit close t+horizon+1.
    return frame.close.shift(-horizon-1)/frame.close.shift(-1)-1
