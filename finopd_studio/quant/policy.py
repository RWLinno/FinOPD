"""Shared deploy/train contract for the learned action policy; no future fields."""
import json,math
import numpy as np
EXPOSURES=np.array([0.,.5,1.])
SYSTEM='You are a quantitative allocation policy. Use only these anonymous market features. Choose one code: A = cash (0 exposure), B = half exposure (0.5), C = full exposure (1.0). Horizon: 5 trading sessions, entry at next close. Transaction cost: 25 basis points round trip. Balance expected return and downside risk. Respond with exactly one letter, A, B, or C.'
def prompt(row):return json.dumps({k:round(float(v),5) for k,v in row['features'].items()},sort_keys=True,separators=(',',':'))
def utilities(row):
    vol5=max(row['features']['volatility_20'],.05)*math.sqrt(5/252)
    return EXPOSURES*(row['forward_return']-.0025)-3*(EXPOSURES*vol5)**2-.25*EXPOSURES*max(row['mdd'],0)
def action_token_ids(tok):
    prefix=tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':'{}'}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    before=tok.encode(prefix,add_special_tokens=False);codes=[]
    for letter in ('A','B','C'):
        after=tok.encode(prefix+letter,add_special_tokens=False)
        assert after[:len(before)]==before and len(after)==len(before)+1, 'Action must be a single token after actual assistant prefix'
        codes.append(after[-1])
    return codes
