"""Explicit close-to-close execution accounting for new engineering experiments."""
import numpy as np

def evaluate(close, proposals, cost_per_turnover_bps=12.5):
    close,proposals=np.asarray(close,float),np.asarray(proposals,float)
    if len(close)!=len(proposals) or len(close)<3: raise ValueError('Aligned prices and proposals required')
    if not np.isfinite(close).all() or (close<=0).any(): raise ValueError('Invalid prices')
    if not np.isfinite(proposals).all() or (proposals<0).any() or (proposals>1).any(): raise ValueError('Long-only exposure must be in [0,1]')
    # Decision after close t; trade at close t+1; P&L starts at t+2.
    held=np.zeros(len(close));held[1:]=proposals[:-1]
    held[-1]=0 # terminal liquidation, no fresh entry on the final close
    earned=np.r_[0,held[:-1]]
    price_return=np.r_[0,close[1:]/close[:-1]-1]
    turnover=np.abs(np.diff(np.r_[0,held]))
    net=earned*price_return-turnover*cost_per_turnover_bps/1e4
    equity=np.cumprod(1+net)
    peak=np.maximum.accumulate(np.r_[1,equity])[1:]
    mdd=float(np.max(1-equity/peak))
    total=float(equity[-1]-1)
    annual=float(equity[-1]**(252/(len(close)-1))-1)
    sd=float(np.std(net[1:],ddof=1))
    return {'CR':total*100,'SR':float(np.mean(net[1:])/sd*np.sqrt(252)) if sd>1e-12 else 0.,
            'MDD':mdd*100,'CAGR':annual*100,'Calmar':annual/mdd if mdd>1e-12 else None,
            'turnover':float(turnover.sum()),'cost_per_turnover_bps':cost_per_turnover_bps,
            'observations':len(close),'terminal_liquidation':True,
            'equity':equity.tolist(),'held_exposure':held.tolist()}
