"""Constrained action probabilities from the evaluated Qwen3.5-9B adapter."""
import hashlib,json,os,threading
from pathlib import Path
import numpy as np
import torch
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field,field_validator
from transformers import AutoModelForImageTextToText,AutoTokenizer
from peft import PeftModel
import uvicorn
from finopd_studio.quant.policy import SYSTEM,EXPOSURES,prompt,action_token_ids
from finopd_studio.quant.feature_contract import FEATURES

base_path=os.environ['FINOPD_BASE_MODEL'];adapter_path=Path(os.environ['FINOPD_ADAPTER'])
tok=AutoTokenizer.from_pretrained(base_path,local_files_only=True);codes=torch.tensor(action_token_ids(tok),device='cuda')
base=AutoModelForImageTextToText.from_pretrained(base_path,dtype=torch.bfloat16,device_map={'':'cuda:0'},local_files_only=True,attn_implementation='sdpa')
model=PeftModel.from_pretrained(base,str(adapter_path),local_files_only=True).eval()
digest=hashlib.sha256((adapter_path/'adapter_model.safetensors').read_bytes()).hexdigest()
lock=threading.Lock();app=FastAPI();model_name='FinOPD-Qwen3.5-9B-Policy'
class Score(BaseModel):
    features:list[dict[str,float]]=Field(min_length=1,max_length=20)
    @field_validator('features')
    @classmethod
    def valid(cls,rows):
        if any(set(r)!=set(FEATURES) or not all(np.isfinite(v) and abs(v)<1e8 for v in r.values()) for r in rows):raise ValueError('Expected finite public feature vector')
        return rows
@app.get('/v1/models')
def models():return {'data':[{'id':'Qwen3.5-9B','task':'grounded research dialogue','adapter_enabled':False},{'id':model_name,'adapter_sha256':digest,'task':'three-action probability policy'}]}
@app.post('/v1/policy/score')
def score(request:Score):
    result=[]
    with lock,torch.inference_mode():
        for f in request.features:
            text=tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':prompt({'features':f})}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
            tokens=tok(text,return_tensors='pt',add_special_tokens=False).to('cuda')
            p=model(**tokens,use_cache=False,logits_to_keep=1).logits[0,-1,codes].float().softmax(-1).cpu().numpy()
            result.append({'probabilities':p.tolist(),'expected_exposure':float(p@EXPOSURES),'model':model_name,'adapter_sha256':digest,'allocation_enabled':False})
    return {'scores':result}
class ChatMessage(BaseModel):
    role: str
    content: str = Field(max_length=50000)
    @field_validator('role')
    @classmethod
    def role_valid(cls, v):
        if v not in ('system', 'user', 'assistant'): raise ValueError('Invalid role')
        return v
class ChatRequest(BaseModel):
    model: str = 'Qwen3.5-9B'
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)
    max_tokens: int = Field(default=700, ge=32, le=1400)
    temperature: float = Field(default=0.1, ge=0, le=1)
@app.post('/v1/chat/completions')
def chat(request: ChatRequest):
    # Exposure-policy LoRA is not trained for analyst dialogue. Use the base model.
    with lock, torch.inference_mode(), model.disable_adapter():
        text = tok.apply_chat_template([m.model_dump() for m in request.messages], tokenize=False,
                                      add_generation_prompt=True, enable_thinking=False)
        tokens = tok(text, return_tensors='pt', add_special_tokens=False).to('cuda')
        count = tokens.input_ids.shape[1]
        if count > 16000: raise HTTPException(413, 'Evidence exceeds 16000 input tokens')
        options = {'max_new_tokens': request.max_tokens, 'do_sample': request.temperature > 0,
                   'pad_token_id': tok.eos_token_id, 'use_cache': True}
        if request.temperature > 0: options.update(temperature=request.temperature, top_p=.9)
        output = model.generate(**tokens, **options)[0, count:]
        content = tok.decode(output, skip_special_tokens=True)
        return {'model': 'Qwen3.5-9B', 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': content},
                'finish_reason': 'length' if len(output) == request.max_tokens else 'stop'}],
                'usage': {'prompt_tokens': count, 'completion_tokens': len(output), 'total_tokens': count + len(output)},
                'provenance': {'adapter_enabled': False, 'purpose': 'grounded research dialogue'}}

if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=int(os.environ.get('FINOPD_MODEL_PORT','8768')))
