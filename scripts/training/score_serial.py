"""Deployment-matched single-example inference, independently parallelizable by model."""
import argparse,json,hashlib,time
from pathlib import Path
import torch
from transformers import AutoModelForImageTextToText,AutoTokenizer
from peft import PeftModel
from safetensors.torch import load_file
from finopd_studio.quant.policy import SYSTEM,prompt,action_token_ids

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--base',required=True);parser.add_argument('--adapter',required=True);parser.add_argument('--data',required=True);parser.add_argument('--output',required=True);parser.add_argument('--mode',choices=['base','adapter'],required=True);a=parser.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    tok=AutoTokenizer.from_pretrained(a.base,local_files_only=True);codes=torch.tensor(action_token_ids(tok),device='cuda')
    model=AutoModelForImageTextToText.from_pretrained(a.base,dtype=torch.bfloat16,device_map={'':'cuda:0'},local_files_only=True,attn_implementation='sdpa')
    if a.mode=='adapter':model=PeftModel.from_pretrained(model,a.adapter,local_files_only=True)
    model.eval();started=time.time();references={}
    if a.mode=='adapter':
        parent=Path(a.adapter).parent;selection=json.loads((parent/'selection.json').read_text());old=json.loads((parent/f"validation_step_{selection['best_step']:04d}.json").read_text())['rows'];references={(r['asset'],r['date']):r['probabilities'] for r in old}
    errors=[]
    for split in ['validation','test']:
        rows=[json.loads(x) for x in (Path(a.data)/(split+'.jsonl')).read_text().splitlines()]
        file=out/(a.mode+'_'+split+'.jsonl')
        with file.open('w') as f,torch.inference_mode():
            for i,row in enumerate(rows):
                text=tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':prompt(row)}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
                tokens=tok(text,return_tensors='pt',add_special_tokens=False).to('cuda')
                p=model(**tokens,use_cache=False,logits_to_keep=1).logits[0,-1,codes].float().softmax(-1).cpu().tolist()
                f.write(json.dumps({'asset':row['asset'],'date':row['date'],'probabilities':p})+'\n')
                old=references.get((row['asset'],row['date']))
                if old:errors.append(max(abs(x-y) for x,y in zip(old,p)))
                if i%250==0:f.flush();print(json.dumps({'mode':a.mode,'split':split,'processed':i+1,'total':len(rows),'seconds':round(time.time()-started,1)}),flush=True)
    verification={'mode':a.mode,'seconds':time.time()-started,'batch_size':1}
    if a.mode=='adapter':
        weights=load_file(str(Path(a.adapter)/'adapter_model.safetensors'));b=[v for k,v in weights.items() if 'lora_B' in k];finite=all(bool(v.isfinite().all()) for v in weights.values());nonzero=sum(bool(v.count_nonzero()) for v in b)
        verification.update(adapter_sha256=hashlib.sha256((Path(a.adapter)/'adapter_model.safetensors').read_bytes()).hexdigest(),reload_max_probability_error=max(errors),reload_samples=len(errors),reload_passed=max(errors)<.02,finite=finite,nonzero_lora_B=nonzero,lora_B_tensors=len(b))
        assert finite and nonzero and max(errors)<.02
    (out/(a.mode+'_verification.json')).write_text(json.dumps(verification,indent=2));print(json.dumps({'finished':True,**verification}),flush=True)

if __name__=='__main__':main()
