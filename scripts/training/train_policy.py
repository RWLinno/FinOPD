"""One-step on-policy hindsight distillation over a constrained exposure action space.

Teacher/behavior are frozen within each fresh microbatch; only then does AdamW
update LoRA. This is a contextual-bandit engineering variant, not full-trajectory OPD.
"""
import argparse,copy,hashlib,json,math,os,random,time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from peft import LoraConfig,get_peft_model
from peft.utils.save_and_load import get_peft_model_state_dict,set_peft_model_state_dict
from transformers import AutoModelForImageTextToText,AutoProcessor

from finopd_studio.quant.policy import EXPOSURES,SYSTEM,prompt,utilities,action_token_ids

def rows(path):return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]

def balanced(rows_,count,seed):
    rng=np.random.default_rng(seed);out=[]
    for asset in sorted({r['asset'] for r in rows_}):
        a=[r for r in rows_ if r['asset']==asset];idx=rng.choice(len(a),min(count,len(a)),replace=False);out.extend(a[i] for i in sorted(idx))
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--base',required=True);p.add_argument('--data',required=True);p.add_argument('--output',required=True);p.add_argument('--steps',type=int,default=64);p.add_argument('--batch',type=int,default=4);p.add_argument('--lr',type=float,default=2e-5);p.add_argument('--seed',type=int,default=42);a=p.parse_args()
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True);random.seed(a.seed);np.random.seed(a.seed);torch.manual_seed(a.seed);torch.cuda.manual_seed_all(a.seed)
    train=rows(Path(a.data)/'train.jsonl');val=balanced(rows(Path(a.data)/'validation.jsonl'),4,735)
    manifest=json.loads((Path(a.data)/'manifest.json').read_text())
    assert max(r['maturity'] for r in train)<'2023-01-01'
    assert min(r['date'] for r in val)>='2023-01-01' and max(r['maturity'] for r in val)<'2025-01-01'
    manifest.update(method='on-policy one-step hindsight action distillation',seed=a.seed,steps=a.steps,batch=a.batch,lr=a.lr,rank=16,validation_episodes=len(val),action_codes={'A':0.,'B':.5,'C':1.},selection='mean validation risk-adjusted net utility',no_test_access_during_training=True)
    (out/'protocol.json').write_text(json.dumps(manifest,indent=2))
    processor=AutoProcessor.from_pretrained(a.base,local_files_only=True);tok=processor.tokenizer
    codes=torch.tensor(action_token_ids(tok),device='cuda')
    base=AutoModelForImageTextToText.from_pretrained(a.base,dtype=torch.bfloat16,device_map={'':'cuda:0'},local_files_only=True,attn_implementation='sdpa')
    model=get_peft_model(base,LoraConfig(r=16,lora_alpha=32,lora_dropout=0.,target_modules=r'.*language_model.*(?:q_proj|v_proj|o_proj|in_proj_qkv|out_proj)$',bias='none'))
    model.enable_input_require_grads();model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
    parameters=[p for p in model.parameters() if p.requires_grad]
    names=[n for n,p in model.named_parameters() if p.requires_grad]
    assert names and all('lora_' in n for n in names)
    (out/'trainable_parameters.json').write_text(json.dumps({'count':sum(p.numel() for p in parameters),'names':names,'action_token_ids':codes.cpu().tolist()},indent=2))
    opt=torch.optim.AdamW(parameters,lr=a.lr,weight_decay=.01)
    cache={}
    def encoded(row,hindsight=None):
        user=prompt(row)
        if hindsight is not None:user+='\nTraining-only matured outcome summary: '+json.dumps(hindsight,separators=(',',':'))+'\nReview the decision in light of its matured outcome.'
        key=user
        if key not in cache:
            t=tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':user}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_tensors='pt')
            cache[key]=t.input_ids if hasattr(t,'input_ids') else t
        return cache[key].to('cuda')
    def logits(tokens):
        return model(input_ids=tokens,attention_mask=torch.ones_like(tokens),use_cache=False,logits_to_keep=1).logits[0,-1,codes].float()
    def evaluate(sample,label):
        model.eval();result=[]
        with torch.no_grad():
            for row in sample:
                p_=logits(encoded(row)).softmax(-1).cpu().numpy();u=utilities(row);expo=float(p_@EXPOSURES)
                result.append({'asset':row['asset'],'date':row['date'],'maturity':row['maturity'],'probabilities':p_.tolist(),'exposure':expo,'forward_return':row['forward_return'],'expected_action_utility':float(p_@u),'net_return':expo*(row['forward_return']-.0025),'oracle_action':int(u.argmax())})
        score=float(np.mean([r['expected_action_utility'] for r in result]));acc=float(np.mean([np.argmax(r['probabilities'])==r['oracle_action'] for r in result]));brier=float(np.mean([np.sum((np.array(r['probabilities'])-np.eye(3)[r['oracle_action']])**2) for r in result]))
        obj={'label':label,'episodes':len(result),'mean_utility':score,'action_accuracy':acc,'brier':brier,'mean_net_episode_return':float(np.mean([r['net_return'] for r in result])),'rows':result}
        (out/f'{label}.json').write_text(json.dumps(obj,indent=2));print(json.dumps({k:v for k,v in obj.items() if k!='rows'}),flush=True);return score
    baseline=evaluate(val,'validation_base');best=-float('inf');best_step=None
    # Sampling order fixed before any validation results. Independent episodes start in cash.
    rng=np.random.default_rng(a.seed);order=rng.permutation(len(train));cursor=0
    logs=out/'training.jsonl';started=time.time()
    for step in range(1,a.steps+1):
        batch=[];model.eval()
        # Target/behavior forwards all occur before parameter mutation.
        with torch.no_grad():
            for _ in range(a.batch):
                row=train[int(order[cursor%len(order)])];cursor+=1;t=encoded(row);ref=logits(t).softmax(-1)
                sampled=int(torch.multinomial(ref,1));u=utilities(row)
                h={'sampled_code':('A','B','C')[sampled],'executed_exposure':float(EXPOSURES[sampled]),'net_return':round(float(EXPOSURES[sampled]*(row['forward_return']-.0025)),6),'utility':round(float(u[sampled]),6),'matured_return':round(row['forward_return'],6),'max_drawdown':round(row['mdd'],6)}
                teacher=logits(encoded(row,h)).softmax(-1)
                # Exact hindsight risk critic tempers language-teacher probabilities.
                target=(teacher.clamp_min(1e-8).log()+torch.tensor(u,device='cuda',dtype=torch.float32)/.02).softmax(-1)
                batch.append((row,t,ref.detach(),target.detach(),sampled,h))
        before={k:v.detach().cpu().clone() for k,v in get_peft_model_state_dict(model).items()};optim_before=copy.deepcopy(opt.state_dict())
        opt.zero_grad(set_to_none=True);model.train();losses=[]
        for row,t,ref,q,sampled,h in batch:
            logp=logits(t).log_softmax(-1);p_=logp.exp();m=.5*(p_+q);js=.5*(p_*(logp-m.log())).sum()+.5*(q*(q.clamp_min(1e-8).log()-m.log())).sum()
            loss=js+.1*(ref*(ref.clamp_min(1e-8).log()-logp)).sum();(loss/a.batch).backward();losses.append(float(loss.detach()))
        grad=float(torch.nn.utils.clip_grad_norm_(parameters,1.));opt.step();model.eval()
        with torch.no_grad():
            drift=max(float((ref*(ref.clamp_min(1e-8).log()-logits(t).log_softmax(-1))).sum()) for _,t,ref,_,_,_ in batch)
        accepted=np.isfinite(drift) and drift<=.1 and np.isfinite(grad)
        if not accepted:
            set_peft_model_state_dict(model,before);opt.load_state_dict(optim_before)
            for group in opt.param_groups:group['lr']*=.5
        rec={'step':step,'loss':float(np.mean(losses)),'gradient_norm':grad,'max_action_kl':drift,'accepted':bool(accepted),'lr':opt.param_groups[0]['lr'],'elapsed_s':time.time()-started,'gpu_peak_bytes':torch.cuda.max_memory_allocated(),'rollouts':[{'asset':r['asset'],'date':r['date'],'maturity':r['maturity'],'sampled_action':s,'behavior_probabilities':ref.cpu().tolist(),'hindsight':h} for r,_,ref,_,s,h in batch]}
        with logs.open('a') as f:f.write(json.dumps(rec)+'\n')
        if step%4==0 or step==1:print(json.dumps({k:v for k,v in rec.items() if k!='rollouts'}),flush=True)
        if step%16==0 or step==a.steps:
            score=evaluate(val,f'validation_step_{step:04d}')
            if score>best:
                best=score;best_step=step;model.save_pretrained(out/'best',safe_serialization=True);tok.save_pretrained(out/'best')
                cfg=out/'best'/'adapter_config.json';d=json.loads(cfg.read_text());d['base_model_name_or_path']='Qwen/Qwen3.5-9B';cfg.write_text(json.dumps(d,indent=2))
                (out/'selection.json').write_text(json.dumps({'best_step':best_step,'best_validation_utility':best,'base_validation_utility':baseline,'improvement':best-baseline,'test_used_for_selection':False},indent=2))
    print(json.dumps({'finished':True,'best_step':best_step,'improvement':best-baseline,'seconds':time.time()-started}),flush=True)
if __name__=='__main__':main()
