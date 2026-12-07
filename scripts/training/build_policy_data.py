"""Privately build temporally disjoint policy episodes from adjusted OHLCV."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
import pandas as pd
from finopd_studio.quant.features import features,from_panel_csv,target

def build(source,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    groups={'train':[],'validation':[],'test':[]}
    for symbol,f in from_panel_csv(source).items():
        x=features(f); y=target(f); dates=pd.Series(f.index,index=f.index).shift(-6)
        # Non-overlapping weekly episodes. Absolute tickers/dates stay out of LM prompts.
        for i in range(80,len(f)-6,6):
            d=f.index[i];end=dates.iloc[i]
            split='train' if end.year<=2022 else 'validation' if d.year>=2023 and end.year<=2024 else 'test' if d.year>=2025 else None
            if not split or not np.isfinite(x.iloc[i]).all():continue
            path=f.close.iloc[i+1:i+7];daily=path.pct_change().dropna()
            groups[split].append({'asset':symbol,'date':str(d.date()),'maturity':str(end.date()),'features':{k:round(float(v),5) for k,v in x.iloc[i].items()},'forward_return':float(y.iloc[i]),'mdd':float((1-path/path.cummax()).max()),'cvar':float(-daily.nsmallest(1).mean())})
    meta={'source_sha256':hashlib.sha256(Path(source).read_bytes()).hexdigest(),'horizon_sessions':5,'execution':'observe close t; enter close t+1; exit close t+6','train_end':'2022-12-31','validation':'2023-01-01..2024-12-31','test':'2025-01-01..2026-05-27','ticker_date_in_prompt':False,'counts':{k:len(v) for k,v in groups.items()}}
    for split,rows in groups.items():
        rows.sort(key=lambda r:(r['date'],r['asset']))
        p=out/f'{split}.jsonl';p.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows));meta[split+'_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    (out/'manifest.json').write_text(json.dumps(meta,indent=2));print(json.dumps(meta,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--output',required=True);a=p.parse_args();build(a.data,a.output)
