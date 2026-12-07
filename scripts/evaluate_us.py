"""New transparent baseline experiment, never a reproduction of paper Table 1.

Select among fixed momentum thresholds on 2023 only. Test the six fixed assets on
2025 exactly once. Adjusted prices are derived consistently from the supplied CSV.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from finopd_studio.evaluation import evaluate
from finopd_studio.market import US_UNIVERSE

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data',required=True)
    p.add_argument('--output',default='outputs/us_chronological.json')
    a=p.parse_args()
    raw=Path(a.data).read_bytes()
    df=pd.read_csv(a.data,parse_dates=['date'])
    results=[]
    for ticker in US_UNIVERSE:
        f=df[df.ticker==ticker].sort_values('date').set_index('date')
        close=f['adj close'] if 'adj close' in f else f.close
        trend=close/close.rolling(50).mean()-1
        momentum=close/close.shift(20)-1
        candidates=[]
        for threshold in [0.,.02,.04,.06]:
            signal=((trend>0)&(momentum>threshold)).astype(float)
            mask=(f.index>='2023-01-01')&(f.index<='2023-12-31')
            metric=evaluate(close[mask],signal[mask])
            candidates.append((metric['SR'],threshold,signal))
        score,threshold,signal=max(candidates,key=lambda x:x[0])
        mask=(f.index>='2025-01-01')&(f.index<='2025-12-31')
        metrics=evaluate(close[mask],signal[mask])
        baseline=evaluate(close[mask],np.ones(mask.sum()))
        results.append({'ticker':ticker,'selection_year':2023,'threshold':threshold,
                        'validation_SR':score,'test_start':str(f.index[mask][0].date()),
                        'test_end':str(f.index[mask][-1].date()),'policy':metrics,'buy_hold':baseline})
    out={'experiment':'public-us-momentum-baseline-v1','paper_reproduction':False,
         'data_sha256':hashlib.sha256(raw).hexdigest(),'assets_fixed_before_test':US_UNIVERSE,
         'costs':'12.5 bps per unit turnover, entry and terminal exit included',
         'timing':'after-close signal t, execution close t+1, first P&L t+2',
         'results':results}
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(out,indent=2,allow_nan=False))
    print(json.dumps([{'ticker':r['ticker'],'CR':round(r['policy']['CR'],3),'SR':round(r['policy']['SR'],3),'MDD':round(r['policy']['MDD'],3)} for r in results],indent=2))
if __name__=='__main__':main()
