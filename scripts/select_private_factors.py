"""Select an external private manifest using training-window IC only."""
import argparse,hashlib,json,warnings
from pathlib import Path
import numpy as np
import pandas as pd
from finopd_studio.quant.features import from_panel_csv,target
from finopd_studio.vendor.finvl.factors.dsl_engine import FactorDSL

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--candidates',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    raw=[json.loads(x) for x in Path(a.candidates).read_text().splitlines() if x.strip()];records=[];seen=set()
    for r in raw:
        if r and r.get('expr') and r['expr'] not in seen:records.append(r);seen.add(r['expr'])
    panel={s:f.loc[:'2022-12-31'] for s,f in from_panel_csv(a.data).items()};scores=[];vectors=[]
    warnings.filterwarnings('ignore');dsl=FactorDSL()
    for i,rec in enumerate(records):
        correlations=[];all_z=[]
        for s,f in panel.items():
            v=dsl.evaluate(rec['expr'],f).replace([np.inf,-np.inf],np.nan)
            z=((v-v.rolling(120,min_periods=60).mean())/(v.rolling(120,min_periods=60).std()+1e-8)).clip(-8,8)
            y=target(f);joined=pd.concat([z,y],axis=1).dropna();joined.columns=['z','y']
            if len(joined)<200 or joined.z.std()<1e-8:continue
            correlations.append(joined.z.corr(joined.y,method='spearman'))
            all_z.extend(joined.z.iloc[::20].tolist())
        finite=np.array(correlations);finite=finite[np.isfinite(finite)]
        if len(finite)<15:continue
        score=abs(float(finite.mean()))/(float(finite.std())+.05)
        scores.append((score,i,float(finite.mean()),len(finite)))
    selected=sorted(scores,reverse=True)[:8]
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(''.join(json.dumps({'name':f'US_PRIVATE_{j:03d}','expr':records[i]['expr'],'Information_Ratio_with_cost':max(.01,score)})+'\n' for j,(score,i,ic,n) in enumerate(selected)))
    report={'selection_end':'2022-12-31','selection_method':'absolute mean per-asset training Spearman IC / (std IC + 0.05)','target':'next-close entry to close t+6','input_candidates':len(records),'valid_candidates':len(scores),'selected':len(selected),'selected_training_ic':[ic for _,_,ic,_ in selected],'manifest_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(Path(a.data).read_bytes()).hexdigest(),'test_or_validation_used':False,'limitation':'Selection IC is in-sample; no performance improvement claim from selection alone.'}
    out.with_suffix('.selection.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
