"""Bounded chronological configuration selection. Keeps the final window separate."""
import argparse,json
from pathlib import Path
from finopd_studio.quant.engine import analyze,Parameters
from finopd_studio.quant.features import from_panel_csv
from finopd_studio.pipeline.factors import load_manifest

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',required=True);parser.add_argument('--private-factors');parser.add_argument('--output',default='outputs/quant_validation');a=parser.parse_args()
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    allframes=from_panel_csv(a.data);frames={s:allframes[s] for s in ['JPM','GS','JNJ','NVDA','CSCO','WMT']}
    banks={'public':None}
    if a.private_factors:banks['private']=load_manifest(Path(a.private_factors))
    results=[];profile={}
    for cutoff in ['2023-12-29','2024-12-31']:
        for pooling in ['individual','pooled']:
            for name,bank in banks.items():
                r=analyze(frames,Parameters(forecast_pooling=pooling),as_of=cutoff,private=bank)
                result={'cutoff':cutoff,'pooling':pooling,'factors':name,'metrics':r['backtest']['metrics'],'solver_failures':r['backtest']['optimizer_failures']};results.append(result);print(json.dumps(result),flush=True)
    for source in banks:
        scores={p:sum(r['metrics']['sharpe'] for r in results if r['pooling']==p and r['factors']==source)/2 for p in ['individual','pooled']}
        profile[source+'_pooling']=max(scores,key=scores.get);profile[source+'_validation_scores']=scores
    profile.update(factor_hash=banks['private'].sha256 if 'private' in banks else None,criterion='mean Sharpe across two noncontiguous 126-session validation windows ending 2023-12-29 and 2024-12-31',test_used=False)
    (out/'validation_grid.json').write_text(json.dumps(results,indent=2));(out/'selected_profile.json').write_text(json.dumps(profile,indent=2))
    # Selection is immutable before the held-out period is evaluated.
    for source,bank in banks.items():
        r=analyze(frames,Parameters(forecast_pooling=profile[source+'_pooling']),as_of='2026-05-27',private=bank)
        (out/f'holdout_{source}.json').write_text(json.dumps(r,indent=2));print(json.dumps({'holdout':source,'metrics':r['backtest']['metrics']}),flush=True)

if __name__=='__main__':main()
