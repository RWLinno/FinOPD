"""Aggregate deployment-matched predictions; never expose episodes in public metrics."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from finopd_studio.quant.policy import EXPOSURES,utilities

def read(path):return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
def main():
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--scores',required=True);p.add_argument('--output',required=True);a=p.parse_args();scores=Path(a.scores)
    verification=json.loads((scores/'adapter_verification.json').read_text());assert verification['reload_passed'] and verification['finite'] and verification['nonzero_lora_B']>0
    base_verification=json.loads((scores/'base_verification.json').read_text());assert base_verification['batch_size']==verification['batch_size']==1
    results={'protocol':'single-example inference matching deployment; selected checkpoint fixed before final test','verification':verification,'base_verification':base_verification}
    for split in ['validation','test']:
        rows=read(Path(a.data)/(split+'.jsonl'));outputs={}
        for mode in ['base','adapter']:
            records=read(scores/(mode+'_'+split+'.jsonl'));assert len(records)==len(rows)
            assert [(r['asset'],r['date']) for r in records]==[(r['asset'],r['date']) for r in rows]
            outputs[mode]=np.array([r['probabilities'] for r in records]);assert np.isfinite(outputs[mode]).all() and np.allclose(outputs[mode].sum(1),1,atol=1e-6)
        u=np.stack([utilities(r) for r in rows]);returns=np.array([r['forward_return'] for r in rows]);summary={}
        for mode,probs in outputs.items():
            exposure=probs@EXPOSURES;summary[mode]={'episodes':len(rows),'mean_utility':float(np.mean(np.sum(probs*u,axis=1))),'mean_net_episode_return':float(np.mean(exposure*(returns-.0025))),'mean_exposure':float(exposure.mean()),'action_accuracy':float(np.mean(probs.argmax(1)==u.argmax(1))),'brier':float(np.mean(np.sum((probs-np.eye(3)[u.argmax(1)])**2,axis=1)))}
        delta=np.sum((outputs['adapter']-outputs['base'])*u,axis=1);dates=sorted({r['date'] for r in rows});daily=np.array([np.mean([delta[i] for i,r in enumerate(rows) if r['date']==d]) for d in dates]);rng=np.random.default_rng(42)
        starts=rng.integers(len(daily),size=(4096,int(np.ceil(len(daily)/4))));indices=((starts[:,:,None]+np.arange(4))%len(daily)).reshape(4096,-1)[:,:len(daily)];bootstrap=daily[indices].mean(1)
        summary.update(utility_difference=float(delta.mean()),date_block_bootstrap_95=np.quantile(bootstrap,[.025,.975]).tolist(),bootstrap_block_observation_dates=4,static_actions={'cash':0.,'half':float(u[:,1].mean()),'full':float(u[:,2].mean())},test_used_for_selection=False)
        results[split]=summary
    v=results['validation'];results['deployment_gate']={'enabled':bool(v['date_block_bootstrap_95'][0]>0 and v['adapter']['mean_utility']>max(v['static_actions'].values())),'criterion':'validation block-bootstrap lower bound above base and mean utility above all static exposure baselines','test_used':False,'portfolio_integration_enabled':False}
    output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))
if __name__=='__main__':main()
