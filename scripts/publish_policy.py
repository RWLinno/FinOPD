"""Publish only evaluated adapter artifacts and aggregate metadata to Hugging Face."""
import argparse,getpass,hashlib,json,os
from pathlib import Path
from huggingface_hub import HfApi

ALLOWED={'README.md','adapter_config.json','adapter_model.safetensors','evaluation.json','selection.json','policy_contract.json'}
def main():
    p=argparse.ArgumentParser();p.add_argument('--folder',required=True);p.add_argument('--repo',default='rwlinno/finopd-qwen3.5-9b-policy');a=p.parse_args();folder=Path(a.folder)
    files={f.name for f in folder.iterdir() if f.is_file()};assert files==ALLOWED,'Release folder must contain only the explicit allowlist'
    metrics=json.loads((folder/'evaluation.json').read_text());v=metrics['verification'];assert v['reload_passed'] and v['finite'] and v['batch_size']==1
    digest=hashlib.sha256((folder/'adapter_model.safetensors').read_bytes()).hexdigest();assert digest==v['adapter_sha256']
    assert json.loads((folder/'adapter_config.json').read_text())['base_model_name_or_path']=='Qwen/Qwen3.5-9B'
    token=os.environ.get('HF_TOKEN') or getpass.getpass('Hugging Face token: ');api=HfApi(token=token)
    assert api.whoami()['name'].lower()=='rwlinno' and a.repo.startswith('rwlinno/')
    api.create_repo(a.repo,repo_type='model',exist_ok=True)
    commit=api.upload_folder(repo_id=a.repo,repo_type='model',folder_path=folder,allow_patterns=sorted(ALLOWED),commit_message='Publish evaluated Qwen3.5-9B exposure-policy adapter')
    info=api.model_info(a.repo,files_metadata=True);remote={f.rfilename:f for f in info.siblings};assert ALLOWED<=set(remote)
    lfs=remote['adapter_model.safetensors'].lfs
    if lfs is not None:assert lfs.sha256==digest
    receipt={'repo':a.repo,'url':'https://huggingface.co/'+a.repo,'commit':info.sha,'adapter_sha256':digest,'files':sorted(ALLOWED)}
    (folder.parent/'hf_upload_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
